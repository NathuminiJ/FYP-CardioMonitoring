from __future__ import annotations

import time

from backend.database.models.clinical import ECGRecording, Prediction
from backend.database.models.enums import PredictionStatus
from backend.errors import APIError
from backend.extensions import db
from backend.services.model_registry import get_model_spec, validate_feature_vector
from backend.services.model_runtime import service_for_pathway


def _quality_ok(recording: ECGRecording) -> tuple[bool, str | None]:
    if recording.sample_count < 1000:
        return False, "insufficient_samples_for_10s_window"
    if recording.sampling_frequency_hz not in {100, 250, 500}:
        return False, "unsupported_sampling_frequency"
    if recording.signal_quality in {"poor", "bad"}:
        return False, "rejected_low_signal_quality"
    return True, None


def _rejected_prediction(recording: ECGRecording, pathway: str, model_id: str, reason: str) -> Prediction:
    status = PredictionStatus.insufficient_data if "insufficient" in reason else PredictionStatus.rejected_low_quality
    pred = Prediction(
        patient_id=recording.patient_id,
        recording_id=recording.id,
        model_id=model_id,
        model_version="n/a",
        pathway=pathway,
        score=None,
        threshold=None,
        predicted_class=None,
        status=status,
        signal_quality=recording.signal_quality,
        input_quality={"accepted": False, "reason": reason},
        processing_duration_ms=0.0,
        data_origin=recording.data_origin,
        details={"label_meaning": "PTB-XL MI-proxy ECG classification (research only)."},
        error=reason,
    )
    db.session.add(pred)
    return pred


def run_prediction_for_recording(
    recording: ECGRecording,
    *,
    pathway: str,
    model_id: str,
    schema_version: str | None = None,
    mode: str = "features",
    preprocessing_ms: float | None = None,
    feature_extraction_ms: float | None = None,
) -> Prediction:
    """Run the explicitly selected frozen model; never infer pathway from feature count."""
    spec = get_model_spec(pathway, model_id)
    ok, reason = _quality_ok(recording)
    if not ok:
        return _rejected_prediction(recording, pathway, model_id, reason or "rejected")

    payload = recording.waveform_json or {}
    features = payload.get("features")
    if not isinstance(features, dict):
        pred = _rejected_prediction(recording, pathway, model_id, "missing_feature_vector")
        pred.model_id = spec.model_id
        return pred
    try:
        features = validate_feature_vector(spec, features, claimed_schema_version=schema_version)
    except APIError:
        raise

    svc = service_for_pathway(pathway)
    started = time.perf_counter()
    result = svc.predict(features, expected_pathway=pathway)
    prediction_ms = (time.perf_counter() - started) * 1000
    if not result.get("success"):
        pred = _rejected_prediction(recording, pathway, model_id, str(result.get("error") or "inference_failed"))
        pred.model_id = spec.model_id
        return pred

    pred = Prediction(
        patient_id=recording.patient_id,
        recording_id=recording.id,
        model_id=result.get("model_id") or spec.model_id,
        model_version=result.get("model_version") or "1.0.0",
        pathway=pathway,
        score=result.get("mi_score"),
        threshold=result.get("threshold"),
        predicted_class=result.get("prediction"),
        status=PredictionStatus.completed,
        signal_quality=recording.signal_quality,
        input_quality={
            "accepted": True,
            "feature_count": len(features),
            "feature_schema_version": spec.schema_version,
            "feature_schema_sha256": spec.schema_sha256,
            "mode": mode,
            "preprocessing_ms": preprocessing_ms if mode == "raw_ecg" else None,
            "feature_extraction_ms": feature_extraction_ms if mode == "raw_ecg" else None,
            "model_inference_ms": prediction_ms,
        },
        processing_duration_ms=prediction_ms,
        data_origin=recording.data_origin,
        details={
            "label_meaning": "PTB-XL MI-proxy ECG classification (research only; not ACS deterioration prediction).",
            "score_space": "calibrated estimator probability for the deployed class; use threshold for class",
            "mode": mode,
        },
    )
    db.session.add(pred)
    db.session.flush()
    recording.prediction_id = pred.id
    recording.processing_status = "predicted"
    return pred
