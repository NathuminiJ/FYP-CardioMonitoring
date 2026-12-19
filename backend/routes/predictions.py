from __future__ import annotations

from datetime import UTC, datetime

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.clinical import ECGRecording, Explanation, Prediction
from backend.database.models.enums import ExplanationStatus
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.services.audit import log_audit
from backend.services.auth import current_user
from backend.services.authorization import require_patient_access
from backend.services.ecg import process_raw_ecg_window
from backend.services.model_registry import get_model_spec
from backend.services.predictions import run_prediction_for_recording


def _pred_payload(p: Prediction) -> dict:
    return {
        "prediction_id": p.id,
        "patient_id": p.patient_id,
        "recording_id": p.recording_id,
        "model_id": p.model_id,
        "model_version": p.model_version,
        "pathway": p.pathway,
        "score": p.score,
        "threshold": p.threshold,
        "predicted_class": p.predicted_class,
        "status": p.status,
        "signal_quality": p.signal_quality,
        "input_quality": p.input_quality,
        "processing_duration_ms": p.processing_duration_ms,
        "data_origin": p.data_origin,
        "details": p.details,
        "error": p.error,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@api_v1.post("/ecg")
@jwt_required()
def ingest_ecg():
    """Submit an ECG. Two research modes: precomputed features or raw calibrated PTB-XL window."""
    user = current_user()
    body = request.get_json(silent=True) or {}
    patient_id = body.get("patient_id")
    if not patient_id:
        raise APIError("VALIDATION_ERROR", "patient_id is required.", 422)
    patient = require_patient_access(user, patient_id)
    if user.role not in {"admin", "clinician"}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can submit ECG recordings.", 403)

    pathway = str(body.get("pathway") or "")
    model_id = str(body.get("model_id") or "")
    if not pathway or not model_id:
        raise APIError("WRONG_PATHWAY", "pathway and model_id are required; model selection is never inferred.", 422)
    spec = get_model_spec(pathway, model_id)

    features = body.get("features")
    samples = body.get("samples_mv")
    schema_version = body.get("feature_schema_version")
    mode = "features"
    preprocessing_ms = feature_ms = None
    if samples is not None:
        if pathway != "B_single_lead":
            raise APIError("WRONG_PATHWAY", "Raw ECG ingestion supports B_single_lead only.", 422)
        if features is not None:
            raise APIError("VALIDATION_ERROR", "Provide either features or samples_mv, not both.", 422)
        raw = process_raw_ecg_window(
            samples_mv=samples,
            fs_hz=int(body.get("sampling_frequency_hz", 100)),
            leads=body.get("leads") or [],
            units=str(body.get("units") or "mV"),
            spec=spec,
            claimed_schema_version=schema_version,
        )
        features = raw.features
        preprocessing_ms = raw.preprocessing_ms
        feature_ms = raw.feature_extraction_ms
        mode = "raw_ecg"
        sample_count = raw.sample_count
        fs = raw.fs_hz
        lead_name = "II"
        waveform_json = {
            "features": features,
            "mode": "raw_ecg",
            "quality_class": raw.quality_class,
            "preprocessing_ms": preprocessing_ms,
            "feature_extraction_ms": feature_ms,
            "sample_count": sample_count,
        }
    else:
        if not isinstance(features, dict):
            raise APIError("VALIDATION_ERROR", "Provide features (research pathway) or samples_mv (raw ECG).", 422)
        sample_count = int(body.get("sample_count") or 1000)
        fs = int(body.get("sampling_frequency_hz", 100))
        lead_name = str(body.get("lead_name") or "II")
        waveform_json = {"features": features, "mode": "features"}

    rec = ECGRecording(
        patient_id=patient.id,
        measured_at=datetime.now(UTC),
        sampling_frequency_hz=fs,
        lead_name=lead_name,
        sample_count=sample_count,
        waveform_json=waveform_json,
        signal_quality=body.get("signal_quality", "good"),
        data_origin=body.get("data_origin", "public_dataset"),
        delivery_mode=body.get("delivery_mode", "replay"),
        source_ref=body.get("source_ref"),
        processing_status="received",
    )
    db.session.add(rec)
    db.session.flush()
    pred = run_prediction_for_recording(
        rec,
        pathway=pathway,
        model_id=model_id,
        schema_version=schema_version,
        mode=mode,
        preprocessing_ms=preprocessing_ms,
        feature_extraction_ms=feature_ms,
    )
    log_audit(
        action="ecg.ingest",
        resource_type="ecg_recording",
        resource_id=rec.id,
        actor_user_id=user.id,
        details={"pathway": pathway, "model_id": model_id, "mode": mode, "prediction_status": pred.status},
    )
    db.session.commit()
    return api_success(
        {
            "recording_id": rec.id,
            "prediction": _pred_payload(pred),
            "mode": mode,
            "feature_schema_version": spec.schema_version,
        },
        status=201,
    )


@api_v1.get("/predictions/<prediction_id>")
@jwt_required()
def get_prediction(prediction_id: str):
    user = current_user()
    p = db.session.get(Prediction, prediction_id)
    if p is None:
        raise APIError("RESOURCE_NOT_FOUND", "Prediction not found.", 404)
    if p.patient_id:
        require_patient_access(user, p.patient_id)
    return api_success(_pred_payload(p))


@api_v1.post("/predictions/<prediction_id>/explanations")
@jwt_required()
def create_explanation(prediction_id: str):
    """Synchronous Phase 6 explanation generation (persistent job queue deferred)."""
    user = current_user()
    p = db.session.get(Prediction, prediction_id)
    if p is None:
        raise APIError("RESOURCE_NOT_FOUND", "Prediction not found.", 404)
    if p.patient_id:
        require_patient_access(user, p.patient_id)
    if p.status != "completed":
        raise APIError("VALIDATION_ERROR", "Explanations require a completed prediction.", 422)
    body = request.get_json(silent=True) or {}
    method = str(body.get("method", "SHAP")).upper()
    if method not in {"SHAP", "LIME"}:
        raise APIError("VALIDATION_ERROR", "method must be SHAP or LIME.", 422)
    rec = db.session.get(ECGRecording, p.recording_id) if p.recording_id else None
    features = (rec.waveform_json or {}).get("features") if rec else None
    if not isinstance(features, dict):
        raise APIError("VALIDATION_ERROR", "Prediction has no stored feature vector for explanation.", 422)

    # Persist a pending explanation before expensive work; if generation fails the row records the failure.
    explanation = Explanation(
        prediction_id=p.id,
        method=method,
        model_version=p.model_version,
        status=ExplanationStatus.pending,
        output_space="uncalibrated_model_estimator_probability_space",
    )
    db.session.add(explanation)
    db.session.flush()

    role = "clinical" if p.pathway == "A_multilead" else "wearable"
    try:
        from ml_engine.explainability.service import ExplanationService

        svc = ExplanationService(role)
        out = svc.explain(features, method=method, case_type="runtime", partition="runtime")
        if out.get("explanation_status") == "completed":
            explanation.status = ExplanationStatus.completed
            explanation.payload = out
            explanation.completed_at = datetime.now(UTC)
        else:
            explanation.status = ExplanationStatus.failed
            explanation.failure_reason = str(out.get("error") or "explanation_failed")
            explanation.payload = out
        explanation.output_space = out.get("output_space") or explanation.output_space
        explanation.fidelity = (
            {"local_fidelity_abs_error": out.get("local_fidelity_abs_error")}
            if "local_fidelity_abs_error" in out
            else None
        )
        explanation.processing_duration_ms = out.get("explanation_duration_ms")
        explanation.cache_hit = bool(out.get("cache_hit"))
    except Exception as exc:  # noqa: BLE001 - explicit failure rows are required
        explanation.status = ExplanationStatus.failed
        explanation.failure_reason = f"{type(exc).__name__}: {exc}"
        explanation.payload = {"error": explanation.failure_reason}

    log_audit(
        action="explanation.create",
        resource_type="explanation",
        resource_id=explanation.id,
        actor_user_id=user.id,
        details={"method": method, "status": explanation.status, "prediction_id": p.id},
    )
    db.session.commit()
    return api_success(
        {
            "explanation_id": explanation.id,
            "prediction_id": p.id,
            "status": explanation.status,
            "cache_hit": explanation.cache_hit,
            "output_space": explanation.output_space,
            "failure_reason": explanation.failure_reason,
            "payload": explanation.payload,
        },
        status=201,
    )


@api_v1.get("/explanations/<explanation_id>")
@jwt_required()
def get_explanation(explanation_id: str):
    user = current_user()
    ex = db.session.get(Explanation, explanation_id)
    if ex is None:
        raise APIError("RESOURCE_NOT_FOUND", "Explanation not found.", 404)
    pred = db.session.get(Prediction, ex.prediction_id)
    if pred and pred.patient_id:
        require_patient_access(user, pred.patient_id)
    return api_success(
        {
            "explanation_id": ex.id,
            "prediction_id": ex.prediction_id,
            "method": ex.method,
            "status": ex.status,
            "output_space": ex.output_space,
            "fidelity": ex.fidelity,
            "cache_hit": ex.cache_hit,
            "failure_reason": ex.failure_reason,
            "payload": ex.payload,
            "created_at": ex.created_at.isoformat(),
        }
    )
