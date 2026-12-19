"""Phase 8 contextual monitoring API and frontend-readiness endpoints.

All outputs are research monitoring events. They do not change the frozen ECG
model and they are never presented as clinical diagnoses or emergency triage.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.clinical import (
    Alert,
    Explanation,
    Notification,
    Prediction,
    SymptomReport,
    TelemetryReading,
)
from backend.database.models.device import Device, DeviceAssignment
from backend.database.models.enums import UserRole
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.services.auth import current_user
from backend.services.authorization import require_patient_access
from backend.services.contextual.policy import load_policy
from backend.services.contextual.service import alert_history, evaluate_and_persist, resolve_alert


def _clinician_only(user) -> None:
    if user.role not in {UserRole.admin, UserRole.clinician}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can review contextual monitoring events.", 403)


def _latest_telemetry(patient_id: str) -> TelemetryReading | None:
    return db.session.scalar(
        db.select(TelemetryReading)
        .where(TelemetryReading.patient_id == patient_id)
        .order_by(TelemetryReading.measured_at.desc())
    )


def _prediction_context(prediction_id: str | None, explanation_id: str | None) -> dict[str, Any]:
    if not prediction_id:
        return {}
    prediction = db.session.get(Prediction, prediction_id)
    if prediction is None:
        raise APIError("RESOURCE_NOT_FOUND", "Prediction not found.", 404)
    explanation = db.session.get(Explanation, explanation_id) if explanation_id else None
    if explanation is None:
        explanation = db.session.scalar(
            db.select(Explanation)
            .where(Explanation.prediction_id == prediction.id, Explanation.method == "SHAP")
            .order_by(Explanation.created_at.desc())
        )
    return {
        "prediction_id": prediction.id,
        "patient_id": prediction.patient_id,
        "status": prediction.status,
        "score": prediction.score,
        "threshold": prediction.threshold,
        "predicted_class": prediction.predicted_class,
        "model_id": prediction.model_id,
        "model_version": prediction.model_version,
        "pathway": prediction.pathway,
        "signal_quality": prediction.signal_quality,
        "explanation_id": explanation.id if explanation else None,
        "input_quality": prediction.input_quality,
    }


def _build_context(body: dict[str, Any], patient) -> dict[str, Any]:
    latest = _latest_telemetry(patient.id)
    payload = (latest.payload or {}) if latest else {}
    activity = payload.get("activity") if isinstance(payload.get("activity"), dict) else {}
    device = None
    if latest and latest.device_id:
        device = db.session.get(Device, latest.device_id)
    external_device_id = body.get("device_id") or (device.device_id if device else None)
    if external_device_id:
        device = db.session.scalar(db.select(Device).where(Device.device_id == external_device_id)) or device
    symptoms = db.session.scalars(
        db.select(SymptomReport)
        .where(
            SymptomReport.patient_id == patient.id,
            SymptomReport.reported_at >= datetime.now(UTC) - timedelta(hours=24),
        )
        .order_by(SymptomReport.reported_at.desc())
        .limit(20)
    ).all()
    prediction = _prediction_context(body.get("prediction_id"), body.get("explanation_id"))
    if prediction and prediction.get("patient_id") and prediction["patient_id"] != patient.id:
        raise APIError("FORBIDDEN", "Prediction belongs to a different patient.", 403)

    def override(key: str, default: Any) -> Any:
        return body[key] if key in body else default

    return {
        "patient_id": patient.id,
        "device_id": external_device_id,
        "device_internal_id": device.id if device else (latest.device_id if latest else None),
        "prediction": prediction or None,
        "signal_quality": override("signal_quality", latest.signal_quality if latest else None),
        "sensor_availability": override("sensor_availability", (latest.sensor_availability or {}) if latest else {}),
        "missing_reasons": override("missing_reasons", (latest.missing_reasons or {}) if latest else {}),
        "measured_at": override(
            "measured_at", latest.measured_at.isoformat() if latest and latest.measured_at else None
        ),
        "activity_class": override("activity_class", activity.get("class")),
        "movement_index": override(
            "movement_index", (activity.get("movement_index") or {}).get("value") if activity else None
        ),
        "battery_percent": override(
            "battery_percent",
            body.get("battery_percent")
            if "battery_percent" in body
            else (latest.battery_percent if latest else (device.battery_percent if device else None)),
        ),
        "device_state": override(
            "device_state",
            ("offline" if device and device.status == "inactive" else "online") if device else "online",
        ),
        "symptoms": override(
            "symptoms",
            [
                {
                    "symptom_code": s.symptom_code,
                    "severity": s.severity,
                    "reported_at": s.reported_at.isoformat() if s.reported_at else None,
                }
                for s in symptoms
            ],
        ),
        "data_origin": override("data_origin", latest.data_origin if latest else "simulated"),
        "now": override("now", datetime.now(UTC).isoformat()),
    }


@api_v1.get("/contextual/policy")
@jwt_required()
def contextual_policy():
    """Expose the exact versioned thresholds used for research monitoring decisions."""
    return api_success(load_policy().public_dict())


@api_v1.post("/contextual/review")
@jwt_required()
def contextual_review():
    """Run the versioned policy against a real prediction and its labelled context."""
    user = current_user()
    _clinician_only(user)
    body = request.get_json(silent=True) or {}
    patient_id = body.get("patient_id")
    prediction = db.session.get(Prediction, body["prediction_id"]) if body.get("prediction_id") else None
    if prediction is not None:
        patient_id = patient_id or prediction.patient_id
    if not patient_id:
        raise APIError("VALIDATION_ERROR", "patient_id or prediction_id is required.", 422)
    patient = require_patient_access(user, patient_id)
    if prediction is not None and prediction.patient_id and prediction.patient_id != patient.id:
        raise APIError("FORBIDDEN", "Prediction belongs to a different patient.", 403)
    context = _build_context(body, patient)
    result = evaluate_and_persist(
        context,
        actor_user_id=user.id,
        auto_resolve=bool(body.get("auto_resolve", False)),
    )
    result["patient_id"] = patient.id
    result["note"] = (
        "Research monitoring events only. Not clinical triage; no diagnosis or clinical recovery is inferred."
    )
    return api_success(result, status=201)


@api_v1.get("/alerts/<alert_id>/history")
@jwt_required()
def alert_history_route(alert_id: str):
    user = current_user()
    alert = db.session.get(Alert, alert_id)
    if alert is None:
        raise APIError("RESOURCE_NOT_FOUND", "Alert not found.", 404)
    require_patient_access(user, alert.patient_id)
    return api_success(alert_history(alert))


@api_v1.post("/alerts/<alert_id>/resolve")
@jwt_required()
def resolve_alert_route(alert_id: str):
    user = current_user()
    _clinician_only(user)
    alert = db.session.get(Alert, alert_id)
    if alert is None:
        raise APIError("RESOURCE_NOT_FOUND", "Alert not found.", 404)
    require_patient_access(user, alert.patient_id)
    body = request.get_json(silent=True) or {}
    return api_success(resolve_alert(alert, actor_user_id=user.id, notes=body.get("notes")))


@api_v1.get("/patients/<patient_id>/monitoring")
@jwt_required()
def patient_monitoring(patient_id: str):
    """Frontend-ready aggregate: readings, device, sensor, model, alerts and notifications."""
    user = current_user()
    patient = require_patient_access(user, patient_id)
    latest = _latest_telemetry(patient.id)
    device = db.session.get(Device, latest.device_id) if latest and latest.device_id else None
    if device is None:
        # No telemetry yet: report the currently assigned device (if any) so connectivity is still visible.
        device = db.session.scalar(
            db.select(Device)
            .join(DeviceAssignment, DeviceAssignment.device_id == Device.id)
            .where(DeviceAssignment.patient_id == patient.id, DeviceAssignment.ends_at.is_(None))
            .order_by(DeviceAssignment.starts_at.desc())
        )
    prediction = db.session.scalar(
        db.select(Prediction).where(Prediction.patient_id == patient.id).order_by(Prediction.created_at.desc())
    )
    explanation = None
    if prediction:
        explanation = db.session.scalar(
            db.select(Explanation)
            .where(Explanation.prediction_id == prediction.id, Explanation.method == "SHAP")
            .order_by(Explanation.created_at.desc())
        )
    alerts = db.session.scalars(
        db.select(Alert)
        .where(Alert.patient_id == patient.id, Alert.status != "resolved")
        .order_by(Alert.created_at.desc())
        .limit(50)
    ).all()
    notification_count = db.session.scalar(
        db.select(db.func.count()).select_from(Notification).where(Notification.recipient_user_id == user.id)
    )
    payload = (latest.payload or {}) if latest else {}
    return api_success(
        {
            "patient": {
                "patient_id": patient.id,
                "display_code": patient.display_code,
                "monitoring_status": patient.monitoring_status,
            },
            "device": {
                "device_id": device.device_id if device else None,
                "status": device.status if device else None,
                "battery_percent": device.battery_percent if device else None,
                "last_seen_at": device.last_seen_at.isoformat() if device and device.last_seen_at else None,
            },
            "latest_reading": {
                "measured_at": latest.measured_at.isoformat() if latest and latest.measured_at else None,
                "heart_rate_bpm": latest.heart_rate_bpm if latest else None,
                "spo2_percent": latest.spo2_percent if latest else None,
                "temperature_c": latest.temperature_c if latest else None,
                "activity_class": (payload.get("activity") or {}).get("class")
                if isinstance(payload.get("activity"), dict)
                else None,
                "movement_index": ((payload.get("activity") or {}).get("movement_index") or {}).get("value")
                if isinstance(payload.get("activity"), dict)
                else None,
                "signal_quality": latest.signal_quality if latest else None,
                "sensor_availability": latest.sensor_availability if latest else {},
                "missing_reasons": latest.missing_reasons if latest else {},
                "data_origin": latest.data_origin if latest else None,
            },
            "latest_model_result": {
                "prediction_id": prediction.id if prediction else None,
                "model_id": prediction.model_id if prediction else None,
                "pathway": prediction.pathway if prediction else None,
                "score": prediction.score if prediction else None,
                "threshold": prediction.threshold if prediction else None,
                "predicted_class": prediction.predicted_class if prediction else None,
                "status": prediction.status if prediction else None,
                "label_note": "PTB-XL MI-proxy research classification; not a clinical diagnosis.",
                "shap_explanation_id": explanation.id if explanation else None,
            },
            "active_alerts": [
                {
                    "alert_id": a.id,
                    "reason": a.reason,
                    "title": a.title,
                    "category": a.category,
                    "priority": a.priority,
                    "status": a.status,
                    "reason_code": (a.details or {}).get("reason_code"),
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in alerts
            ],
            "notification_count": notification_count or 0,
            "safety_note": (
                "Experimental research monitoring; synthetic telemetry and public PTB-XL ECG "
                "are not synchronised clinical measurements."
            ),
        }
    )


@api_v1.get("/explanations/<explanation_id>/patient-view")
@jwt_required()
def patient_explanation_view(explanation_id: str):
    """Patient-friendly view of a genuine SHAP/LIME explanation with explicit limits."""
    user = current_user()
    explanation = db.session.get(Explanation, explanation_id)
    if explanation is None:
        raise APIError("RESOURCE_NOT_FOUND", "Explanation not found.", 404)
    prediction = db.session.get(Prediction, explanation.prediction_id)
    if prediction and prediction.patient_id:
        require_patient_access(user, prediction.patient_id)
    payload = explanation.payload or {}
    factors = []
    for row in (payload.get("top_features") or [])[:5]:
        if not isinstance(row, dict):
            continue
        factors.append(
            {
                "description": row.get("description") or row.get("feature_id") or row.get("feature"),
                "direction": "toward_higher_score" if row.get("contribution", 0) > 0 else "toward_lower_score",
            }
        )
    return api_success(
        {
            "explanation_id": explanation.id,
            "method": explanation.method,
            "status": explanation.status,
            "patient_summary": payload.get("patient_summary")
            or "The research model based its classification on ECG patterns. This is not a medical diagnosis.",
            "factors": factors,
            "output_space": explanation.output_space,
            "limitations": payload.get("limitations")
            or "Explains model behaviour only, not physiological causation or future health outcomes.",
            "safety_note": (
                "This explains the research model, not why a monitoring event was generated. "
                "Monitoring reasons are shown on the alert."
            ),
        }
    )
