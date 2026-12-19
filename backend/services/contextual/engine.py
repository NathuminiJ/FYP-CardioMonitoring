"""Pure contextual decision engine (no database, no model execution).

The engine reads an already-computed frozen ECG score and independently verified
context. It returns transparent findings with reason codes. It deliberately does
not invent a combined cardiovascular probability: model classification and
contextual monitoring reasons remain separately identifiable.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from backend.services.contextual.policy import MonitoringPolicy


@dataclass(frozen=True)
class Finding:
    reason_code: str
    category: str
    priority: str
    title: str
    explanation: str
    observations: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason_code": self.reason_code,
            "category": self.category,
            "priority": self.priority,
            "title": self.title,
            "explanation": self.explanation,
            "observations": self.observations,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class Evaluation:
    findings: tuple[Finding, ...]
    decision_ms: float
    policy_id: str
    context_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "decision_ms": self.decision_ms,
            "findings": [f.to_dict() for f in self.findings],
            "context_summary": self.context_summary,
        }


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _make(policy: MonitoringPolicy, reason_code: str, **kwargs: Any) -> Finding:
    rule = policy.rule(reason_code)
    priority = policy.priority_for(reason_code)
    return Finding(
        reason_code=reason_code,
        category=rule["category"],
        priority=priority,
        title=rule["title"],
        explanation=rule["explanation"],
        **kwargs,
    )


def evaluate(context: dict[str, Any], policy: MonitoringPolicy) -> Evaluation:
    """Evaluate context against the policy; return findings in deterministic order.

    ``context`` accepts: prediction (dict|None), signal_quality (str|None),
    sensor_availability (dict), missing_reasons (dict), measured_at (ISO/ts),
    activity_class (str), movement_index (number), battery_percent (number),
    device_state (online|offline), symptoms (list of dict), now (ISO/ts).
    """
    started = time.perf_counter()
    findings: list[Finding] = []
    prediction = context.get("prediction") if isinstance(context.get("prediction"), dict) else None
    quality = str(context.get("signal_quality") or "").strip().lower()
    poor_quality = {str(q).lower() for q in policy.thresholds["poor_signal_quality"]}
    acceptable_quality = {str(q).lower() for q in policy.thresholds["min_acceptable_signal_quality"]}

    # 1. Frozen model classification result: use its frozen threshold verbatim.
    if prediction and str(prediction.get("status")) == "completed":
        score = _number(prediction.get("score"))
        threshold = _number(prediction.get("threshold"))
        if score is None or threshold is None:
            findings.append(
                _make(
                    policy,
                    "ECG_SIGNAL_INSUFFICIENT",
                    observations={"reason": "completed_prediction_without_score_or_threshold"},
                    evidence={"prediction_id": prediction.get("prediction_id")},
                )
            )
        elif score >= threshold:
            findings.append(
                _make(
                    policy,
                    "ECG_SCORE_ABOVE_FROZEN_THRESHOLD",
                    observations={
                        "model_id": prediction.get("model_id"),
                        "pathway": prediction.get("pathway"),
                        "score": score,
                        "frozen_threshold": threshold,
                        "predicted_class": prediction.get("predicted_class"),
                        "activity_class": context.get("activity_class") or "unknown",
                        "signal_quality": quality or "unknown",
                    },
                    evidence={
                        "prediction_id": prediction.get("prediction_id"),
                        "explanation_id": prediction.get("explanation_id"),
                        "threshold_source": "frozen_phase4_experiment_manifest",
                    },
                )
            )
        # A below-threshold score creates no alert; it is an observation only.
    elif prediction and str(prediction.get("status")) in {"insufficient_data", "rejected_low_quality", "error"}:
        findings.append(
            _make(
                policy,
                "ECG_SIGNAL_INSUFFICIENT",
                observations={
                    "reason": prediction.get("status"),
                    "quality": quality or "unknown",
                    "signal_quality": prediction.get("signal_quality"),
                },
                evidence={"prediction_id": prediction.get("prediction_id")},
            )
        )

    # 2. Quality may independently make an ECG window uninterpretable. Triggered
    #    on its own even when no score exists; never used to suppress a score.
    if (
        quality
        and quality not in acceptable_quality
        and (not prediction or str(prediction.get("status")) != "completed")
    ):
        findings.append(
            _make(
                policy,
                "ECG_SIGNAL_INSUFFICIENT",
                observations={"quality": quality, "poor_classes": sorted(poor_quality)},
                evidence={"source": "ecg_context"},
            )
        )

    # 3. Explicitly missing sensor readings (null is missing; 0 is a real value).
    missing = context.get("missing_reasons") if isinstance(context.get("missing_reasons"), dict) else {}
    if missing:
        findings.append(
            _make(
                policy,
                "PHYSIOLOGICAL_DATA_MISSING",
                observations={"missing_reasons": dict(missing), "fields": sorted(missing)},
                evidence={"source": "simulated_telemetry"},
            )
        )

    # 4. Data freshness is reported separately from measurement values.
    measured_at = _parse_time(context.get("measured_at"))
    now = _parse_time(context.get("now")) or datetime.now(UTC)
    stale_after = float(policy.thresholds["stale_after_s"])
    age_s: float | None = None
    if measured_at is not None:
        age_s = max(0.0, (now - measured_at).total_seconds())
        if age_s > stale_after:
            findings.append(
                _make(
                    policy,
                    "MONITORING_DATA_STALE",
                    observations={"age_s": round(age_s, 2), "stale_after_s": stale_after},
                    evidence={"measured_at": measured_at.isoformat()},
                )
            )

    # 5. Sensor availability is explicit and must not be inferred from values.
    availability = context.get("sensor_availability") if isinstance(context.get("sensor_availability"), dict) else {}
    unavailable = [name for name, present in availability.items() if present is False]
    if unavailable:
        findings.append(
            _make(
                policy,
                "SENSOR_DISCONNECTED",
                observations={"unavailable_sensors": sorted(unavailable), "availability": dict(availability)},
                evidence={"source": "simulated_telemetry"},
            )
        )

    # 6/7. Device connectivity and battery are maintenance events, kept apart
    #      from ECG-related monitoring events.
    device_state = str(context.get("device_state") or "online").strip().lower()
    if device_state in {"offline", "disconnected", "lost"}:
        findings.append(
            _make(
                policy,
                "DEVICE_CONNECTIVITY_INTERRUPTION",
                observations={"device_state": device_state},
                evidence={"device_id": context.get("device_id")},
            )
        )
    battery = _number(context.get("battery_percent"))
    if battery is not None and battery <= float(policy.thresholds["low_battery_percent"]):
        severity = "critical" if battery <= float(policy.thresholds["critical_battery_percent"]) else "warning"
        findings.append(
            _make(
                policy,
                "BATTERY_LOW",
                observations={
                    "battery_percent": battery,
                    "low_threshold": float(policy.thresholds["low_battery_percent"]),
                    "severity": severity,
                },
                evidence={"device_id": context.get("device_id")},
            )
        )

    # 8. Recent patient-reported symptoms are context only, never a blended score.
    review_codes = {str(c).lower() for c in policy.thresholds["symptom_codes_requiring_review"]}
    matching = []
    symptoms = context.get("symptoms") if isinstance(context.get("symptoms"), list) else []
    for symptom in symptoms:
        if isinstance(symptom, dict) and str(symptom.get("symptom_code") or "").strip().lower() in review_codes:
            matching.append(
                {
                    "symptom_code": symptom.get("symptom_code"),
                    "severity": symptom.get("severity"),
                    "reported_at": symptom.get("reported_at"),
                }
            )
    if matching:
        findings.append(
            _make(
                policy,
                "SYMPTOM_REQUIRES_REVIEW",
                observations={"symptoms": matching, "review_codes": sorted(review_codes)},
                evidence={"source": "patient_reported"},
            )
        )

    # Deduplicate identical reason codes within one evaluation while keeping order.
    seen: set[str] = set()
    unique = []
    for finding in findings:
        if finding.reason_code in seen:
            continue
        seen.add(finding.reason_code)
        unique.append(finding)
    decision_ms = (time.perf_counter() - started) * 1000
    return Evaluation(
        findings=tuple(unique),
        decision_ms=decision_ms,
        policy_id=policy.identifier,
        context_summary={
            "patient_id": context.get("patient_id"),
            "device_id": context.get("device_id"),
            "signal_quality": quality or None,
            "activity_class": context.get("activity_class"),
            "device_state": device_state,
            "data_age_s": round(age_s, 2) if age_s is not None else None,
            "prediction_status": prediction.get("status") if prediction else None,
        },
    )
