from __future__ import annotations

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.clinical import (
    Alert,
    ECGRecording,
    Explanation,
    Prediction,
    TelemetryReading,
)
from backend.database.models.device import Device
from backend.database.models.enums import UserRole
from backend.database.models.patient import PatientProfile
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.services.audit import log_audit
from backend.services.auth import current_user
from backend.services.authorization import authorized_patient_ids_query, require_patient_access


def _patient_payload(p: PatientProfile, *, include_phi: bool = True) -> dict:
    data = {
        "patient_id": p.id,
        "display_code": p.display_code,
        "monitoring_status": p.monitoring_status,
        "sex": p.sex,
        "discharge_date": p.discharge_date.isoformat() if p.discharge_date else None,
        "primary_clinician_id": p.primary_clinician_id,
        "data_source": p.data_source,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    if include_phi:
        data.update(
            {
                "given_name": p.given_name,
                "family_name": p.family_name,
                "date_of_birth": p.date_of_birth.isoformat() if p.date_of_birth else None,
                "contact_phone": p.contact_phone,
                "clinical_notes": p.clinical_notes,
            }
        )
    return data


@api_v1.get("/patients")
@jwt_required()
def list_patients():
    user = current_user()
    q = db.select(PatientProfile).where(PatientProfile.id.in_(authorized_patient_ids_query(user)))
    status = request.args.get("status")
    search = (request.args.get("search") or "").strip().lower()
    if status:
        q = q.where(PatientProfile.monitoring_status == status)
    if search:
        like = f"%{search}%"
        q = q.where(
            (db.func.lower(PatientProfile.given_name).like(like))
            | (db.func.lower(PatientProfile.family_name).like(like))
            | (db.func.lower(PatientProfile.display_code).like(like))
        )
    page = max(int(request.args.get("page", 1)), 1)
    per_page = min(max(int(request.args.get("per_page", 20)), 1), 100)
    total = db.session.scalar(db.select(db.func.count()).select_from(q.subquery())) or 0
    rows = db.session.scalars(
        q.order_by(PatientProfile.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    ).all()
    include_phi = user.role in {UserRole.admin, UserRole.clinician}
    return api_success(
        {
            "items": [_patient_payload(p, include_phi=include_phi) for p in rows],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total_items": total,
                "total_pages": (total + per_page - 1) // per_page,
            },
        }
    )


@api_v1.post("/patients")
@jwt_required()
def create_patient():
    user = current_user()
    if user.role not in {UserRole.admin, UserRole.clinician}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can register patients.", 403)
    body = request.get_json(silent=True) or {}
    required = ["given_name", "family_name", "display_code"]
    missing = [k for k in required if not body.get(k)]
    if missing:
        raise APIError("VALIDATION_ERROR", "Missing required fields.", 422, {"missing": missing})
    p = PatientProfile(
        display_code=str(body["display_code"]).strip(),
        given_name=str(body["given_name"]).strip(),
        family_name=str(body["family_name"]).strip(),
        sex=(body.get("sex") or "unknown"),
        contact_phone=body.get("contact_phone"),
        clinical_notes=body.get("clinical_notes"),
        primary_clinician_id=body.get("primary_clinician_id") or (user.id if user.role == UserRole.clinician else None),
        data_source=body.get("data_source") or "manual_entry",
    )
    db.session.add(p)
    log_audit(action="patient.create", resource_type="patient", resource_id=p.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(_patient_payload(p), status=201)


@api_v1.get("/patients/<patient_id>")
@jwt_required()
def get_patient(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    return api_success(_patient_payload(p, include_phi=user.role != UserRole.patient or p.user_id == user.id))


@api_v1.patch("/patients/<patient_id>")
@jwt_required()
def update_patient(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    if user.role not in {UserRole.admin, UserRole.clinician}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can update patients.", 403)
    body = request.get_json(silent=True) or {}
    for field in [
        "given_name",
        "family_name",
        "sex",
        "contact_phone",
        "clinical_notes",
        "monitoring_status",
        "primary_clinician_id",
    ]:
        if field in body:
            setattr(p, field, body[field])
    log_audit(action="patient.update", resource_type="patient", resource_id=p.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(_patient_payload(p))


@api_v1.get("/patients/<patient_id>/summary")
@jwt_required()
def patient_summary(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    latest_telemetry = db.session.scalar(
        db.select(TelemetryReading)
        .where(TelemetryReading.patient_id == p.id)
        .order_by(TelemetryReading.measured_at.desc())
    )
    latest_prediction = db.session.scalar(
        db.select(Prediction).where(Prediction.patient_id == p.id).order_by(Prediction.created_at.desc())
    )
    open_alerts = (
        db.session.scalar(
            db.select(db.func.count()).select_from(Alert).where(Alert.patient_id == p.id, Alert.status == "open")
        )
        or 0
    )
    latest_expl = None
    if latest_prediction:
        latest_expl = db.session.scalar(
            db.select(Explanation)
            .where(Explanation.prediction_id == latest_prediction.id)
            .order_by(Explanation.created_at.desc())
        )
    return api_success(
        {
            "patient": _patient_payload(
                p, include_phi=user.role in {UserRole.admin, UserRole.clinician} or p.user_id == user.id
            ),
            "latest_telemetry": {
                "measured_at": latest_telemetry.measured_at.isoformat() if latest_telemetry else None,
                "heart_rate_bpm": latest_telemetry.heart_rate_bpm if latest_telemetry else None,
                "spo2_percent": latest_telemetry.spo2_percent if latest_telemetry else None,
                "temperature_c": latest_telemetry.temperature_c if latest_telemetry else None,
                "signal_quality": latest_telemetry.signal_quality if latest_telemetry else None,
                "data_origin": latest_telemetry.data_origin if latest_telemetry else None,
            }
            if latest_telemetry
            else None,
            "latest_prediction": {
                "prediction_id": latest_prediction.id,
                "score": latest_prediction.score,
                "threshold": latest_prediction.threshold,
                "predicted_class": latest_prediction.predicted_class,
                "status": latest_prediction.status,
                "model_id": latest_prediction.model_id,
                "created_at": latest_prediction.created_at.isoformat(),
                "data_origin": latest_prediction.data_origin,
            }
            if latest_prediction
            else None,
            "latest_explanation": {
                "explanation_id": latest_expl.id,
                "method": latest_expl.method,
                "status": latest_expl.status,
            }
            if latest_expl
            else None,
            "open_alerts": open_alerts,
        }
    )


def _activity_class(r: TelemetryReading) -> str | None:
    activity = (r.payload or {}).get("activity")
    return activity.get("class") if isinstance(activity, dict) else None


@api_v1.get("/patients/<patient_id>/telemetry")
@jwt_required()
def patient_telemetry(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    page = max(int(request.args.get("page", 1)), 1)
    per_page = min(max(int(request.args.get("per_page", 50)), 1), 200)
    q = (
        db.select(TelemetryReading)
        .where(TelemetryReading.patient_id == p.id)
        .order_by(TelemetryReading.measured_at.desc())
    )
    total = db.session.scalar(db.select(db.func.count()).select_from(q.subquery())) or 0
    rows = db.session.scalars(q.offset((page - 1) * per_page).limit(per_page)).all()
    return api_success(
        {
            "items": [
                {
                    "id": r.id,
                    "measured_at": r.measured_at.isoformat(),
                    "heart_rate_bpm": r.heart_rate_bpm,
                    "spo2_percent": r.spo2_percent,
                    "temperature_c": r.temperature_c,
                    "movement_index": r.movement_index,
                    "activity_class": _activity_class(r),
                    "battery_percent": r.battery_percent,
                    "signal_quality": r.signal_quality,
                    "sensor_availability": r.sensor_availability,
                    "missing_reasons": r.missing_reasons,
                    "data_origin": r.data_origin,
                    "delivery_mode": r.delivery_mode,
                }
                for r in rows
            ],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total_items": total,
                "total_pages": (total + per_page - 1) // per_page,
            },
        }
    )


@api_v1.get("/patients/<patient_id>/telemetry/latest")
@jwt_required()
def patient_latest_telemetry(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    r = db.session.scalar(
        db.select(TelemetryReading)
        .where(TelemetryReading.patient_id == p.id)
        .order_by(TelemetryReading.measured_at.desc())
    )
    if not r:
        return api_success(None)
    return api_success(
        {
            "id": r.id,
            "measured_at": r.measured_at.isoformat(),
            "heart_rate_bpm": r.heart_rate_bpm,
            "spo2_percent": r.spo2_percent,
            "temperature_c": r.temperature_c,
            "movement_index": r.movement_index,
            "activity_class": _activity_class(r),
            "battery_percent": r.battery_percent,
            "signal_quality": r.signal_quality,
            "sensor_availability": r.sensor_availability,
            "missing_reasons": r.missing_reasons,
            "data_origin": r.data_origin,
        }
    )


@api_v1.get("/patients/<patient_id>/predictions")
@jwt_required()
def patient_predictions(patient_id: str):
    user = current_user()
    p = require_patient_access(user, patient_id)
    rows = db.session.scalars(
        db.select(Prediction).where(Prediction.patient_id == p.id).order_by(Prediction.created_at.desc()).limit(50)
    ).all()
    return api_success(
        {
            "items": [
                {
                    "prediction_id": r.id,
                    "model_id": r.model_id,
                    "model_version": r.model_version,
                    "pathway": r.pathway,
                    "score": r.score,
                    "threshold": r.threshold,
                    "predicted_class": r.predicted_class,
                    "status": r.status,
                    "signal_quality": r.signal_quality,
                    "processing_duration_ms": r.processing_duration_ms,
                    "created_at": r.created_at.isoformat(),
                    "data_origin": r.data_origin,
                }
                for r in rows
            ]
        }
    )


@api_v1.get("/patients/<patient_id>/ecg")
@jwt_required()
def patient_ecg_recordings(patient_id: str):
    """List stored ECG recordings (metadata only; fetch samples via GET /ecg/<recording_id>)."""
    user = current_user()
    p = require_patient_access(user, patient_id)
    limit = min(max(int(request.args.get("limit", 20)), 1), 100)
    rows = db.session.scalars(
        db.select(ECGRecording)
        .where(ECGRecording.patient_id == p.id)
        .order_by(ECGRecording.measured_at.desc())
        .limit(limit)
    ).all()
    return api_success(
        {
            "items": [
                {
                    "recording_id": r.id,
                    "measured_at": r.measured_at.isoformat() if r.measured_at else None,
                    "received_at": r.created_at.isoformat() if r.created_at else None,
                    "device_id": r.device_id,
                    "sampling_frequency_hz": r.sampling_frequency_hz,
                    "sample_count": r.sample_count,
                    "lead_name": r.lead_name,
                    "signal_quality": r.signal_quality,
                    "data_origin": r.data_origin,
                    "delivery_mode": r.delivery_mode,
                    "processing_status": r.processing_status,
                    "prediction_id": r.prediction_id,
                }
                for r in rows
            ]
        }
    )


@api_v1.get("/dashboard/summary")
@jwt_required()
def dashboard_summary():
    user = current_user()
    ids_q = authorized_patient_ids_query(user)
    patient_count = (
        db.session.scalar(db.select(db.func.count()).select_from(PatientProfile).where(PatientProfile.id.in_(ids_q)))
        or 0
    )
    open_alerts = (
        db.session.scalar(
            db.select(db.func.count()).select_from(Alert).where(Alert.status == "open", Alert.patient_id.in_(ids_q))
        )
        or 0
    )
    active_devices = (
        db.session.scalar(db.select(db.func.count()).select_from(Device).where(Device.status == "active")) or 0
    )
    recent_predictions = (
        db.session.scalar(db.select(db.func.count()).select_from(Prediction).where(Prediction.patient_id.in_(ids_q)))
        or 0
    )
    pending_explanations = (
        db.session.scalar(db.select(db.func.count()).select_from(Explanation).where(Explanation.status == "pending"))
        or 0
    )
    return api_success(
        {
            "scope": "authorized",
            "totals": {
                "patients": patient_count,
                "active_devices": active_devices,
                "open_alerts": open_alerts,
                "predictions": recent_predictions,
                "pending_explanations": pending_explanations,
            },
            "notes": [
                "Counts are derived from the local database for the authenticated user's authorised scope.",
                "No clinical deterioration prediction is claimed.",
            ],
        }
    )
