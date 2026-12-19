"""Versioned structured explanation contract for Phase 6 backend integration."""

from __future__ import annotations

EXPLANATION_SCHEMA_VERSION = "1.0.0"

EXPLANATION_SCHEMA = {
    "schema_version": EXPLANATION_SCHEMA_VERSION,
    "type": "object",
    "required": [
        "schema_version",
        "explanation_id",
        "prediction_id",
        "model_id",
        "model_version",
        "pathway",
        "method",
        "prediction_score",
        "classification_threshold",
        "predicted_class",
        "explanation_status",
        "output_space",
        "top_features",
        "explanation_duration_ms",
        "generated_at",
        "clinician_summary",
        "patient_summary",
        "limitations",
    ],
    "properties": {
        "schema_version": {"type": "string"},
        "explanation_id": {"type": "string"},
        "prediction_id": {"type": "string"},
        "model_id": {"type": "string"},
        "model_version": {"type": "string"},
        "pathway": {"type": "string", "enum": ["A_multilead", "B_single_lead"]},
        "method": {"type": "string", "enum": ["SHAP", "LIME"]},
        "prediction_score": {"type": "number"},
        "classification_threshold": {"type": "number"},
        "predicted_class": {"type": "integer", "enum": [0, 1]},
        "explanation_status": {"type": "string", "enum": ["pending", "completed", "failed"]},
        "base_value": {"type": ["number", "null"]},
        "output_space": {"type": "string"},
        "top_features": {"type": "array"},
        "explanation_duration_ms": {"type": "number"},
        "generated_at": {"type": "string"},
        "clinician_summary": {"type": "string"},
        "patient_summary": {"type": "string"},
        "limitations": {"type": "array", "items": {"type": "string"}},
        "error": {"type": ["string", "null"]},
    },
}


def validate_explanation_payload(payload: dict) -> list[str]:
    errors = []
    for key in EXPLANATION_SCHEMA["required"]:
        if key not in payload:
            errors.append(f"missing:{key}")
    if payload.get("schema_version") != EXPLANATION_SCHEMA_VERSION:
        errors.append("unsupported_schema_version")
    if payload.get("pathway") not in {"A_multilead", "B_single_lead"}:
        errors.append("invalid_pathway")
    if payload.get("method") not in {"SHAP", "LIME"}:
        errors.append("invalid_method")
    if payload.get("explanation_status") not in {"pending", "completed", "failed"}:
        errors.append("invalid_status")
    score = payload.get("prediction_score")
    if not isinstance(score, (int, float)):
        errors.append("invalid_prediction_score")
    thr = payload.get("classification_threshold")
    if not isinstance(thr, (int, float)) or not (0 <= float(thr) <= 1):
        errors.append("invalid_threshold")
    if payload.get("predicted_class") not in {0, 1}:
        errors.append("invalid_predicted_class")
    if not isinstance(payload.get("top_features"), list):
        errors.append("invalid_top_features")
    return errors
