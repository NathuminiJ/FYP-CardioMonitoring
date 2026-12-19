"""Persistence side of the Phase 8 contextual monitoring engine.

Creates/updates existing ``Alert`` rows, keeps a state-transition trail in each
alert's ``details``, emits in-system notifications and audit events, and applies
cooldown/escalation. A repeated event updates the open alert rather than adding
an identical new one. No alert is removed silently and a decreasing model score
never marks a patient clinically recovered.
"""

from __future__ import annotations

import copy
import time
from datetime import UTC, datetime
from typing import Any

from backend.database.models.clinical import Alert, Notification
from backend.database.models.enums import AlertStatus, UserRole
from backend.database.models.patient import PatientProfile
from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db
from backend.services.audit import log_audit
from backend.services.contextual.engine import Evaluation, Finding, evaluate
from backend.services.contextual.policy import MonitoringPolicy, load_policy

PRIORITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
AUTO_RESOLVABLE_CATEGORIES = {
    "device_connectivity",
    "device_maintenance",
    "insufficient_ecg_signal_quality",
    "missing_physiological_data",
    "sensor_disconnection",
    "stale_monitoring_data",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime | None = None) -> str:
    return (moment or _now()).isoformat()


def _transition(action: str, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"at": _stamp(), "action": action}
    payload.update(extra)
    return payload


def _alert_details(alert: Alert) -> dict[str, Any]:
    details = copy.deepcopy(alert.details or {})
    if not isinstance(details.get("transitions"), list):
        details["transitions"] = []
    return details


def _active_matching(*, patient_id: str | None, category: str, reason_code: str) -> Alert | None:
    """Find the most recent non-resolved alert for the same reason in the cooldown window."""
    rows = db.session.scalars(
        db.select(Alert)
        .where(
            Alert.patient_id == patient_id,
            Alert.category == category,
            Alert.status.in_([AlertStatus.open, AlertStatus.acknowledged]),
        )
        .order_by(Alert.created_at.desc())
        .limit(50)
    ).all()
    for row in rows:
        details = row.details or {}
        if isinstance(details, dict) and details.get("reason_code") == reason_code:
            return row
    return None


def _escalated_priority(alert: Alert, repeats: int, policy: MonitoringPolicy) -> str | None:
    """Escalate a repeated non-critical event to a review priority, capped at high.

    Escalation is a research workflow aid, never an automatic clinical triage
    decision; ``critical`` is never assigned automatically.
    """
    threshold = int(policy.thresholds["escalate_after_repeats"])
    if repeats < threshold:
        return None
    current = str(alert.priority)
    if current in {"info", "low"}:
        return "medium"
    if current == "medium":
        return "high"
    return None


def _notify(alert: Alert, patient: PatientProfile | None, finding: Finding, policy: MonitoringPolicy) -> int:
    """Create in-system notifications only; no SMS, email or emergency service contact."""
    recipients: list[User] = []
    clinicians = db.session.scalars(db.select(User).where(User.role == UserRole.clinician)).all()
    recipients.extend(clinicians)
    if patient and patient.user_id:
        patient_user = db.session.get(User, patient.user_id)
        if patient_user and patient_user not in recipients:
            recipients.append(patient_user)
    priority_label = policy.priority_labels.get(finding.priority, finding.priority)
    for user in recipients:
        if user.role == UserRole.patient:
            message = (
                f"Research monitoring update ({priority_label}): {finding.title}. "
                "This is an experimental software demonstration, not a clinical diagnosis. "
                "Please contact your care team if you feel unwell."
            )
        else:
            message = (
                f"Research monitoring alert ({priority_label}) for {patient.display_code if patient else 'unknown'}: "
                f"{finding.reason_code}. {finding.explanation}"
            )
        db.session.add(
            Notification(
                recipient_user_id=user.id,
                patient_id=alert.patient_id,
                alert_id=alert.id,
                message=message,
                is_read=False,
            )
        )
    return len(recipients)


def _persist_finding(
    finding: Finding,
    *,
    context: dict[str, Any],
    policy: MonitoringPolicy,
    patient_id: str | None,
    actor_user_id: str | None,
) -> dict[str, Any]:
    details: dict[str, Any] = {"transitions": []}
    now = _now()
    existing = _active_matching(patient_id=patient_id, category=finding.category, reason_code=finding.reason_code)
    if existing is not None:
        created_at = existing.created_at
        if created_at is not None and created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        age_s = (now - created_at).total_seconds() if created_at is not None else float("inf")
        cooldown = policy.cooldown_s(finding.category)
        if age_s > cooldown:
            existing = None  # outside cooldown: a new independent event
    if existing is not None:
        alert = existing
        alert_details = _alert_details(alert)
        repeats = int(alert_details.get("repeat_count", 1)) + 1
        alert_details["repeat_count"] = repeats
        alert_details["last_observation"] = finding.observations
        alert_details["last_seen_at"] = _stamp(now)
        escalation = _escalated_priority(alert, repeats, policy)
        alert_details["transitions"].append(
            _transition(
                "repeated",
                reason_code=finding.reason_code,
                repeat_count=repeats,
                cooldown_s=policy.cooldown_s(finding.category),
                escalated_to=escalation,
                observations=finding.observations,
                policy_id=policy.identifier,
            )
        )
        if escalation:
            alert.priority = escalation
        alert.details = alert_details
        log_audit(
            action="contextual_alert.repeat",
            resource_type="alert",
            resource_id=alert.id,
            actor_user_id=actor_user_id,
            details={"reason_code": finding.reason_code, "repeat_count": repeats, "escalated_to": escalation},
        )
        return {
            "alert_id": alert.id,
            "reason_code": finding.reason_code,
            "action": "repeated",
            "repeat_count": repeats,
            "priority": alert.priority,
            "escalated_to": escalation,
        }

    details.update(
        {
            "reason_code": finding.reason_code,
            "rule_version": policy.identifier,
            "policy_id": policy.policy_id,
            "parameters": {
                "stale_after_s": policy.thresholds["stale_after_s"],
                "low_battery_percent": policy.thresholds["low_battery_percent"],
                "escalate_after_repeats": policy.thresholds["escalate_after_repeats"],
                "cooldown_s": policy.cooldown_s(finding.category),
            },
            "observations": finding.observations,
            "evidence": finding.evidence,
            "context": {
                "activity_class": context.get("activity_class"),
                "signal_quality": context.get("signal_quality"),
                "device_state": context.get("device_state"),
                "data_origin": context.get("data_origin", "simulated"),
            },
            "repeat_count": 1,
            "label": policy.label,
            "separation": {
                "model_explanation": "Explains the frozen model classification only (SHAP/LIME).",
                "contextual_reasons": finding.reason_code,
            },
            "transitions": [_transition("created", reason_code=finding.reason_code, priority=finding.priority)],
        }
    )
    patient = db.session.get(PatientProfile, patient_id) if patient_id else None
    alert = Alert(
        patient_id=patient_id,
        device_id=context.get("device_internal_id"),
        prediction_id=finding.evidence.get("prediction_id"),
        category=finding.category,
        priority=finding.priority,
        status=AlertStatus.open,
        reason=finding.explanation,
        title=finding.title,
        details=details,
        data_origin=str(context.get("data_origin", "simulated")),
    )
    db.session.add(alert)
    db.session.flush()
    notification_count = _notify(alert, patient, finding, policy)
    details["notifications_created"] = notification_count
    alert.details = details
    log_audit(
        action="contextual_alert.created",
        resource_type="alert",
        resource_id=alert.id,
        actor_user_id=actor_user_id,
        details={
            "reason_code": finding.reason_code,
            "category": finding.category,
            "priority": finding.priority,
            "policy_id": policy.identifier,
            "prediction_id": alert.prediction_id,
        },
    )
    return {
        "alert_id": alert.id,
        "reason_code": finding.reason_code,
        "action": "created",
        "repeat_count": 1,
        "priority": finding.priority,
        "notifications_created": notification_count,
    }


def evaluate_and_persist(
    context: dict[str, Any],
    *,
    policy: MonitoringPolicy | None = None,
    actor_user_id: str | None = None,
    auto_resolve: bool = False,
) -> dict[str, Any]:
    """Evaluate policy and persist findings atomically. Returns an audit-ready result."""
    active_policy = policy or load_policy()
    persisted_before = time.perf_counter()
    evaluation: Evaluation = evaluate(context, active_policy)
    persistence_ms = 0.0
    results = []
    try:
        for finding in evaluation.findings:
            results.append(
                _persist_finding(
                    finding,
                    context=context,
                    policy=active_policy,
                    patient_id=context.get("patient_id"),
                    actor_user_id=actor_user_id,
                )
            )
        resolved: list[str] = []
        if auto_resolve:
            resolved = auto_resolve_contextual_events(
                patient_id=str(context.get("patient_id")),
                actor_user_id=actor_user_id,
                note=(
                    "Contextual observations returned to the stable demonstration state. "
                    "No clinical recovery is inferred."
                ),
            )
        persistence_ms = (time.perf_counter() - persisted_before) * 1000
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return {
        "policy_id": active_policy.identifier,
        "evaluation": evaluation.to_dict(),
        "alerts": results,
        "auto_resolved": resolved,
        "persistence_ms": persistence_ms,
    }


def auto_resolve_contextual_events(*, patient_id: str, actor_user_id: str | None, note: str) -> list[str]:
    """Resolve only non-ECG contextual events on explicit recovery; never close ECG alerts."""
    rows = db.session.scalars(
        db.select(Alert).where(
            Alert.patient_id == patient_id,
            Alert.status.in_([AlertStatus.open, AlertStatus.acknowledged]),
        )
    ).all()
    resolved: list[str] = []
    for alert in rows:
        if alert.category not in AUTO_RESOLVABLE_CATEGORIES:
            continue
        details = _alert_details(alert)
        details["transitions"].append(
            _transition(
                "auto_resolved",
                reason_code=details.get("reason_code"),
                note=note,
                actor_user_id=actor_user_id,
                clinical_recovery_claimed=False,
            )
        )
        details["resolution_reason"] = "contextual_observations_stable"
        alert.details = details
        alert.status = AlertStatus.resolved
        alert.resolved_at = _now()
        alert.resolved_by_user_id = actor_user_id
        alert.resolution_notes = note
        log_audit(
            action="contextual_alert.auto_resolved",
            resource_type="alert",
            resource_id=alert.id,
            actor_user_id=actor_user_id,
            details={"note": note, "category": alert.category},
        )
        resolved.append(alert.id)
    return resolved


def resolve_alert(alert: Alert, *, actor_user_id: str | None, notes: str | None) -> dict[str, Any]:
    """Manual clinician resolution: records state transition and never implies recovery."""
    if alert.status == AlertStatus.resolved:
        raise APIError("CONFLICT", "Alert is already resolved.", 409)
    details = _alert_details(alert)
    details["transitions"].append(
        _transition(
            "resolved_manually",
            reason_code=details.get("reason_code"),
            previous_status=alert.status,
            actor_user_id=actor_user_id,
            clinical_recovery_claimed=False,
        )
    )
    alert.details = details
    alert.status = AlertStatus.resolved
    alert.resolved_at = _now()
    alert.resolved_by_user_id = actor_user_id
    alert.resolution_notes = notes or "Resolved by authorised reviewer; no clinical recovery inferred."
    log_audit(
        action="contextual_alert.resolved",
        resource_type="alert",
        resource_id=alert.id,
        actor_user_id=actor_user_id,
        details={"notes": alert.resolution_notes},
    )
    db.session.commit()
    return {
        "alert_id": alert.id,
        "status": alert.status,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
        "resolution_notes": alert.resolution_notes,
        "transitions": details["transitions"],
    }


def alert_history(alert: Alert) -> dict[str, Any]:
    details = _alert_details(alert)
    return {
        "alert_id": alert.id,
        "status": alert.status,
        "priority": alert.priority,
        "reason_code": details.get("reason_code"),
        "rule_version": details.get("rule_version"),
        "repeat_count": details.get("repeat_count", 1),
        "transitions": details["transitions"],
        "observations": details.get("observations"),
        "evidence": details.get("evidence"),
        "resolution_notes": alert.resolution_notes,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }
