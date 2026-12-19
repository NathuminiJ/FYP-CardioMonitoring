"""Frozen model registry and explicit pathway/schema verification.

The API never guesses a model from the number of supplied features. A request must
name the pathway and model ID; both are checked against the frozen Phase 4
manifest, and the exact feature names/order/schema version are checked against the
frozen schema file whose checksum is recorded in that manifest.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from backend.errors import APIError

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = "phase4-fast-20261218"
MANIFEST_PATH = ROOT / "results" / "experiments" / EXPERIMENT / "experiment_manifest.json"
MANIFEST_SHA_PATH = MANIFEST_PATH.with_suffix(".sha256")  # experiment_manifest.sha256

ALLOWED_MODELS = {
    "A_multilead": "A_multilead__xgboost__v1",
    "B_single_lead": "B_single_lead__random_forest__v1",
}


@dataclass(frozen=True)
class ModelSpec:
    pathway: str
    model_id: str
    artifact_path: Path
    artifact_sha256: str
    schema_path: Path
    schema_sha256: str
    schema_version: str
    feature_names: tuple[str, ...]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_verified_manifest() -> dict:
    """Load the frozen manifest only after verifying its SHA-256 sidecar."""
    if not MANIFEST_PATH.exists():
        raise APIError("MODEL_UNAVAILABLE", "Frozen experiment manifest is missing.", 503)
    if not MANIFEST_SHA_PATH.exists():
        raise APIError("MODEL_UNAVAILABLE", "Frozen experiment manifest checksum sidecar is missing.", 503)
    raw = MANIFEST_PATH.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    expected = ""
    for line in MANIFEST_SHA_PATH.read_text().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] in {MANIFEST_PATH.name, str(MANIFEST_PATH)}:
            expected = parts[0].lower()
            break
    if not expected:
        raise APIError("MODEL_UNAVAILABLE", "Manifest checksum sidecar is malformed.", 503)
    if actual != expected:
        raise APIError("MODEL_CHECKSUM_MISMATCH", "Frozen manifest checksum verification failed.", 503)
    return json.loads(raw)


def get_model_spec(pathway: str, model_id: str) -> ModelSpec:
    if pathway not in ALLOWED_MODELS:
        raise APIError("WRONG_PATHWAY", f"Unsupported pathway {pathway!r}.", 422)
    if model_id != ALLOWED_MODELS[pathway]:
        raise APIError("WRONG_PATHWAY", f"Model {model_id!r} is not the frozen model for {pathway}.", 422)

    manifest = load_verified_manifest()
    aliases = manifest.get("selected_artifact_aliases", {})
    alias = aliases.get("selected_clinical" if pathway == "A_multilead" else "selected_wearable")
    if not alias or alias.get("model_id") != model_id:
        raise APIError(
            "WRONG_PATHWAY",
            "Requested model does not match the frozen experiment selection.",
            422,
        )

    schema_info = manifest.get("feature_schemas", {}).get(pathway)
    if not schema_info:
        raise APIError("MODEL_UNAVAILABLE", f"No frozen feature schema for {pathway}.", 503)
    schema_path = ROOT / schema_info["path"]
    if not schema_path.exists() or sha256_file(schema_path) != schema_info["sha256"]:
        raise APIError("MODEL_CHECKSUM_MISMATCH", "Frozen feature schema checksum verification failed.", 503)
    schema = json.loads(schema_path.read_text())
    features = tuple(schema.get("roles", {}).get("feature", []))
    if len(features) != schema_info.get("feature_count") or len(features) != schema.get("feature_count"):
        raise APIError("MODEL_UNAVAILABLE", "Frozen feature schema count mismatch.", 503)

    return ModelSpec(
        pathway=pathway,
        model_id=model_id,
        artifact_path=ROOT / alias["artifact_path"],
        artifact_sha256=alias["artifact_sha256"],
        schema_path=schema_path,
        schema_sha256=schema_info["sha256"],
        schema_version=str(schema.get("schema_version")),
        feature_names=features,
    )


def validate_feature_vector(spec: ModelSpec, features: dict, claimed_schema_version: str | None = None) -> dict:
    """Validate exact names, ordering and schema version before model inference."""
    if claimed_schema_version is not None and str(claimed_schema_version) != spec.schema_version:
        raise APIError(
            "FEATURE_SCHEMA_MISMATCH",
            f"Expected feature schema version {spec.schema_version}, got {claimed_schema_version}.",
            422,
        )
    if not isinstance(features, dict):
        raise APIError("FEATURE_SCHEMA_MISMATCH", "features must be an object.", 422)
    missing = [name for name in spec.feature_names if name not in features]
    extra = [name for name in features if name not in spec.feature_names]
    if missing or extra:
        raise APIError(
            "FEATURE_SCHEMA_MISMATCH",
            "Feature names do not match the frozen schema.",
            422,
            {"missing": missing, "extra": extra},
        )
    ordered = {name: features[name] for name in spec.feature_names}
    for name, value in ordered.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise APIError("FEATURE_SCHEMA_MISMATCH", f"Feature {name!r} must be numeric.", 422)
        if value is not None and value != value:  # NaN
            raise APIError("FEATURE_SCHEMA_MISMATCH", f"Feature {name!r} is not finite.", 422)
    return ordered
