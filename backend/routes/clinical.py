from __future__ import annotations

import copy
from datetime import UTC, datetime

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.clinical import Alert, Notification, SymptomReport, WeightRecord
from backend.database.models.enums import AlertStatus, UserRole
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.services.audit import log_audit
from backend.services.auth import current_user
from backend.services.authorization import authorized_patient_ids_query, require_patient_access


@api_v1.get("/alerts")
@jwt_required()
def list_alerts():
    user = current_user()
    q = db.select(Alert).where(Alert.patient_id.in_(authorized_patient_ids_query(user)))
    status = request.args.get("status")
    if status:
        q = q.where(Alert.status == status)
    rows = db.session.scalars(q.order_by(Alert.created_at.desc()).limit(100)).all()
    return api_success(
        {
            "items": [
                {
                    "id": a.id,
                    "patient_id": a.patient_id,
                    "category": a.category,
                    "priority": a.priority,
                    "status": a.status,
                    "title": a.title,
                    "reason": a.reason,
                    "details": a.details,
                    "data_origin": a.data_origin,
                    "created_at": a.created_at.isoformat(),
                }
                for a in rows
            ]
        }
    )


@api_v1.post("/alerts/<alert_id>/acknowledge")
@jwt_required()
def acknowledge_alert(alert_id: str):
    user = current_user()
    alert = db.session.get(Alert, alert_id)
    if alert is None:
        raise APIError("RESOURCE_NOT_FOUND", "Alert not found.", 404)
    require_patient_access(user, alert.patient_id)
    if user.role not in {UserRole.admin, UserRole.clinician}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can acknowledge alerts.", 403)
    alert.status = AlertStatus.acknowledged
    alert.acknowledged_at = datetime.now(UTC)
    details = copy.deepcopy(alert.details or {})
    transitions = details.get("transitions") if isinstance(details.get("transitions"), list) else []
    transitions.append(
        {
            "at": alert.acknowledged_at.isoformat(),
            "action": "acknowledged",
            "actor_user_id": user.id,
        }
    )
    details["transitions"] = transitions
    alert.details = details
    log_audit(action="alert.acknowledge", resource_type="alert", resource_id=alert.id, actor_user_id=user.id)
    db.session.commit()
    return api_success({"id": alert.id, "status": alert.status})


@api_v1.get("/patients/<patient_id>/symptoms")
@jwt_required()
def list_symptoms(patient_id: str):
    user = current_user()
    require_patient_access(user, patient_id)
    rows = db.session.scalars(
        db.select(SymptomReport)
        .where(SymptomReport.patient_id == patient_id)
        .order_by(SymptomReport.reported_at.desc())
        .limit(100)
    ).all()
    return api_success(
        {
            "items": [
                {
                    "id": r.id,
                    "symptom_code": r.symptom_code,
                    "severity": r.severity,
                    "notes": r.notes,
                    "reported_at": r.reported_at.isoformat(),
                    "data_origin": r.data_origin,
                }
                for r in rows
            ]
        }
    )


@api_v1.post("/patients/<patient_id>/symptoms")
@jwt_required()
def create_symptom(patient_id: str):
    user = current_user()
    patient = require_patient_access(user, patient_id)
    body = request.get_json(silent=True) or {}
    symptom_code = str(body.get("symptom_code") or "").strip()
    if not symptom_code:
        raise APIError("VALIDATION_ERROR", "symptom_code is required.", 422)
    report = SymptomReport(
        patient_id=patient.id,
        reported_by_user_id=user.id,
        symptom_code=symptom_code,
        severity=body.get("severity"),
        notes=body.get("notes") or body.get("free_text"),
        reported_at=datetime.now(UTC),
        data_origin=body.get("data_origin", "manual_entry"),
    )
    db.session.add(report)
    log_audit(action="symptom.create", resource_type="symptom_report", resource_id=report.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(
        {"id": report.id, "symptom_code": report.symptom_code, "reported_at": report.reported_at.isoformat()},
        status=201,
    )


@api_v1.get("/patients/<patient_id>/weights")
@jwt_required()
def list_weights(patient_id: str):
    user = current_user()
    require_patient_access(user, patient_id)
    rows = db.session.scalars(
        db.select(WeightRecord)
        .where(WeightRecord.patient_id == patient_id)
        .order_by(WeightRecord.measured_at.desc())
        .limit(100)
    ).all()
    return api_success(
        {
            "items": [
                {
                    "id": r.id,
                    "weight_kg": r.weight_kg,
                    "measured_at": r.measured_at.isoformat(),
                    "data_origin": r.data_origin,
                    "notes": r.notes,
                }
                for r in rows
            ]
        }
    )


@api_v1.post("/patients/<patient_id>/weights")
@jwt_required()
def create_weight(patient_id: str):
    user = current_user()
    patient = require_patient_access(user, patient_id)
    body = request.get_json(silent=True) or {}
    weight = body.get("weight_kg")
    if weight is None:
        raise APIError("VALIDATION_ERROR", "weight_kg is required.", 422)
    try:
        weight_val = float(weight)
    except (TypeError, ValueError) as exc:
        raise APIError("VALIDATION_ERROR", "weight_kg must be a number.", 422) from exc
    if not (20 <= weight_val <= 400):
        raise APIError("VALIDATION_ERROR", "weight_kg must be between 20 and 400.", 422)
    rec = WeightRecord(
        patient_id=patient.id,
        recorded_by_user_id=user.id,
        weight_kg=weight_val,
        measured_at=datetime.now(UTC),
        data_origin=body.get("data_origin", "manual_entry"),
        notes=body.get("notes"),
    )
    db.session.add(rec)
    log_audit(action="weight.create", resource_type="weight_record", resource_id=rec.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(
        {"id": rec.id, "weight_kg": rec.weight_kg, "measured_at": rec.measured_at.isoformat()}, status=201
    )


@api_v1.get("/notifications")
@jwt_required()
def list_notifications():
    user = current_user()
    rows = db.session.scalars(
        db.select(Notification)
        .where(Notification.recipient_user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).all()
    return api_success(
        {
            "items": [
                {
                    "id": n.id,
                    "patient_id": n.patient_id,
                    "alert_id": n.alert_id,
                    "is_read": n.is_read,
                    "message": n.message,
                    "created_at": n.created_at.isoformat(),
                    "read_at": n.read_at.isoformat() if n.read_at else None,
                }
                for n in rows
            ]
        }
    )


@api_v1.post("/notifications/<notification_id>/read")
@jwt_required()
def mark_notification_read(notification_id: str):
    user = current_user()
    n = db.session.get(Notification, notification_id)
    if n is None or n.recipient_user_id != user.id:
        raise APIError("RESOURCE_NOT_FOUND", "Notification not found.", 404)
    n.is_read = True
    n.read_at = datetime.now(UTC)
    db.session.commit()
    return api_success({"id": n.id, "is_read": n.is_read})
