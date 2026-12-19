"""Load frozen Phase 4 models once and run real inference."""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.model_registry import ALLOWED_MODELS, get_model_spec, load_verified_manifest
from ml_engine.inference.phase4 import Phase4InferenceService


@dataclass
class LoadedModels:
    clinical: Phase4InferenceService
    wearable: Phase4InferenceService
    manifest: dict


_CACHE: LoadedModels | None = None


def load_models() -> LoadedModels:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    manifest = load_verified_manifest()
    clinical_spec = get_model_spec("A_multilead", ALLOWED_MODELS["A_multilead"])
    wearable_spec = get_model_spec("B_single_lead", ALLOWED_MODELS["B_single_lead"])
    # Phase4InferenceService -> FrozenModel re-checks each artifact SHA-256 on load.
    clinical = Phase4InferenceService(clinical_spec.artifact_path, clinical_spec.artifact_sha256, "A_multilead")
    wearable = Phase4InferenceService(wearable_spec.artifact_path, wearable_spec.artifact_sha256, "B_single_lead")
    _CACHE = LoadedModels(clinical=clinical, wearable=wearable, manifest=manifest)
    return _CACHE


def service_for_pathway(pathway: str) -> Phase4InferenceService:
    models = load_models()
    if pathway == "A_multilead":
        return models.clinical
    if pathway == "B_single_lead":
        return models.wearable
    raise ValueError(f"Unsupported pathway: {pathway}")
