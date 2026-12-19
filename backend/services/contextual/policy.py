"""Versioned, configurable research monitoring policy.

The policy is a plain JSON file so a reviewer can see every threshold and reason
code without reading Python. It is validated on load; an invalid or tampered
policy fails closed with an ``APIError`` rather than silently relaxing rules.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.errors import APIError

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_POLICY_PATH = ROOT / "config" / "contextual_policy.json"
CACHE_TTL_S = 5.0

_cache: tuple[float, MonitoringPolicy] | None = None


@dataclass(frozen=True)
class MonitoringPolicy:
    policy_id: str
    version: str
    label: str
    status: str
    description: str
    safety_note: str
    thresholds: dict[str, Any]
    priorities: dict[str, str]
    reason_codes: dict[str, dict[str, str]]
    priority_labels: dict[str, str]

    @property
    def identifier(self) -> str:
        return f"{self.policy_id}@{self.version}"

    def rule(self, reason_code: str) -> dict[str, str]:
        rule = self.reason_codes.get(reason_code)
        if not rule:
            raise APIError("POLICY_ERROR", f"Unknown reason code {reason_code!r}.", 500)
        return rule

    def priority_for(self, reason_code: str) -> str:
        category = self.rule(reason_code)["category"]
        priority = self.priorities.get(category)
        if priority not in {"info", "low", "medium", "high", "critical"}:
            raise APIError("POLICY_ERROR", f"No valid priority for category {category!r}.", 500)
        return priority

    def cooldown_s(self, category: str) -> float:
        return float(self.thresholds["cooldown_s"].get(category, 300.0))

    def public_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "version": self.version,
            "identifier": self.identifier,
            "status": self.status,
            "description": self.description,
            "label": self.label,
            "safety_note": self.safety_note,
            "thresholds": self.thresholds,
            "priorities": self.priorities,
            "priority_labels": self.priority_labels,
            "reason_codes": sorted(self.reason_codes),
        }


def _validate(raw: dict[str, Any]) -> MonitoringPolicy:
    required = {
        "policy_id",
        "version",
        "label",
        "status",
        "description",
        "safety_note",
        "thresholds",
        "priorities",
        "reason_codes",
        "priority_labels",
    }
    missing = required - set(raw)
    if missing:
        raise APIError("POLICY_ERROR", f"Policy is missing keys: {sorted(missing)}.", 500)
    thresholds = raw["thresholds"]
    for key in (
        "low_battery_percent",
        "critical_battery_percent",
        "stale_after_s",
        "escalate_after_repeats",
        "cooldown_s",
        "min_acceptable_signal_quality",
        "poor_signal_quality",
        "symptom_codes_requiring_review",
    ):
        if key not in thresholds:
            raise APIError("POLICY_ERROR", f"Policy threshold {key!r} is missing.", 500)
    if float(thresholds["critical_battery_percent"]) > float(thresholds["low_battery_percent"]):
        raise APIError("POLICY_ERROR", "Critical battery threshold cannot exceed low battery threshold.", 500)
    if float(thresholds["stale_after_s"]) <= 0 or int(thresholds["escalate_after_repeats"]) < 2:
        raise APIError("POLICY_ERROR", "Policy freshness/escalation thresholds are invalid.", 500)
    for code, rule in raw["reason_codes"].items():
        if not isinstance(rule, dict) or not {"category", "title", "explanation"} <= set(rule):
            raise APIError("POLICY_ERROR", f"Reason code {code!r} is malformed.", 500)
        if rule["category"] not in raw["priorities"]:
            raise APIError("POLICY_ERROR", f"Reason code {code!r} has no priority category.", 500)
    return MonitoringPolicy(
        policy_id=str(raw["policy_id"]),
        version=str(raw["version"]),
        label=str(raw["label"]),
        status=str(raw["status"]),
        description=str(raw["description"]),
        safety_note=str(raw["safety_note"]),
        thresholds=thresholds,
        priorities=raw["priorities"],
        reason_codes=raw["reason_codes"],
        priority_labels=raw["priority_labels"],
    )


def load_policy(path: Path | None = None, *, refresh: bool = False) -> MonitoringPolicy:
    """Load and validate the policy; cache briefly to avoid repeated disk reads."""
    global _cache
    target = path or DEFAULT_POLICY_PATH
    if not refresh and target == DEFAULT_POLICY_PATH and _cache is not None:
        cached_at, cached = _cache
        if time.monotonic() - cached_at < CACHE_TTL_S:
            return cached
    if not target.exists():
        raise APIError("POLICY_ERROR", "Contextual monitoring policy file is missing.", 500)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise APIError("POLICY_ERROR", "Contextual monitoring policy could not be parsed.", 500) from exc
    if not isinstance(raw, dict):
        raise APIError("POLICY_ERROR", "Contextual monitoring policy must be an object.", 500)
    policy = _validate(raw)
    if target == DEFAULT_POLICY_PATH:
        _cache = (time.monotonic(), policy)
    return policy
