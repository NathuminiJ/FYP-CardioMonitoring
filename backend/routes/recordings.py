"""MQTT-ingested ECG recording inspection and explicit frozen-model inference.

The MQTT subscriber persists ECG packets but never runs AI inference in its
callbacks or worker. This module provides the explicit, authenticated step that
runs the frozen Phase 3 pipeline and Phase 4 model on a stored mV recording.
"""

from __future__ import annotations

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.clinical import ECGRecording
from backend.database.models.enums import UserRole
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.routes.predictions import _pred_payload
from backend.services.audit import log_audit
from backend.services.auth import current_user
from backend.services.authorization import require_patient_access
from backend.services.ecg import process_raw_ecg_window
from backend.services.model_registry import get_model_spec
from backend.services.predictions import run_prediction_for_recording


@api_v1.get("/ecg/<recording_id>")
@jwt_required()
def get_recording(recording_id: str):
    user = current_user()
    recording = db.session.get(ECGRecording, recording_id)
    if recording is None:
        raise APIError("RESOURCE_NOT_FOUND", "ECG recording not found.", 404)
    if recording.patient_id:
        require_patient_access(user, recording.patient_id)
    waveform = recording.waveform_json or {}
    return api_success(
        {
            "recording_id": recording.id,
            "patient_id": recording.patient_id,
            "device_id": recording.device_id,
            "measured_at": recording.measured_at.isoformat() if recording.measured_at else None,
            "sampling_frequency_hz": recording.sampling_frequency_hz,
            "sample_count": recording.sample_count,
            "units": waveform.get("unit"),
            "leads": waveform.get("leads"),
            "signal_quality": recording.signal_quality,
            "data_origin": recording.data_origin,
            "delivery_mode": recording.delivery_mode,
            "source_ref": recording.source_ref,
            "processing_status": recording.processing_status,
            "prediction_id": recording.prediction_id,
            "waveform": {"samples": waveform.get("samples"), "quality": waveform.get("quality")},
        }
    )


@api_v1.post("/ecg/<recording_id>/infer")
@jwt_required()
def infer_recording(recording_id: str):
    """Run the selected frozen model on an MQTT-persisted calibrated mV ECG window."""
    user = current_user()
    if user.role not in {UserRole.admin, UserRole.clinician}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can run model inference.", 403)
    recording = db.session.get(ECGRecording, recording_id)
    if recording is None:
        raise APIError("RESOURCE_NOT_FOUND", "ECG recording not found.", 404)
    if recording.patient_id:
        require_patient_access(user, recording.patient_id)
    body = request.get_json(silent=True) or {}
    pathway = str(body.get("pathway") or "")
    model_id = str(body.get("model_id") or "")
    if not pathway or not model_id:
        raise APIError("WRONG_PATHWAY", "pathway and model_id are required; model selection is never inferred.", 422)
    spec = get_model_spec(pathway, model_id)

    waveform = dict(recording.waveform_json or {})
    samples = waveform.get("samples")
    if samples is None:
        raise APIError("VALIDATION_ERROR", "This recording has no sample array for raw inference.", 422)
    raw = process_raw_ecg_window(
        samples_mv=samples,
        fs_hz=int(recording.sampling_frequency_hz),
        leads=waveform.get("leads") or [],
        units=str(waveform.get("unit") or "mV"),
        spec=spec,
        claimed_schema_version=body.get("feature_schema_version"),
    )
    waveform["features"] = raw.features
    waveform["mode"] = "raw_ecg"
    waveform["quality_class"] = raw.quality_class
    recording.waveform_json = waveform
    prediction = run_prediction_for_recording(
        recording,
        pathway=pathway,
        model_id=model_id,
        schema_version=spec.schema_version,
        mode="raw_ecg",
        preprocessing_ms=raw.preprocessing_ms,
        feature_extraction_ms=raw.feature_extraction_ms,
    )
    log_audit(
        action="ecg.infer_stored_recording",
        resource_type="ecg_recording",
        resource_id=recording.id,
        actor_user_id=user.id,
        details={
            "pathway": pathway,
            "model_id": model_id,
            "prediction_status": prediction.status,
            "source_ref": recording.source_ref,
        },
    )
    db.session.commit()
    return api_success(
        {
            "recording_id": recording.id,
            "prediction": _pred_payload(prediction),
            "mode": "raw_ecg",
            "source": "mqtt_persisted_recording",
            "preprocessing_ms": raw.preprocessing_ms,
            "feature_extraction_ms": raw.feature_extraction_ms,
        },
        status=201,
    )
