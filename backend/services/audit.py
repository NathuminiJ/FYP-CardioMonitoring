from __future__ import annotations

from typing import Any

from flask import has_request_context
from flask_jwt_extended import get_jwt_identity

from backend.database.models.clinical import AuditLog
from backend.extensions import db
from backend.responses import current_request_id


def log_audit(
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
    actor_user_id: str | None = None,
) -> AuditLog:
    actor = actor_user_id
    if actor is None and has_request_context():
        try:
            actor = get_jwt_identity()
        except Exception:  # noqa: BLE001 - JWT identity is unavailable outside authenticated requests
            actor = None
    payload = dict(details or {})
    if has_request_context():
        payload.setdefault("request_id", current_request_id())
    event = AuditLog(
        actor_user_id=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        details=payload or None,
    )
    db.session.add(event)
    return event
