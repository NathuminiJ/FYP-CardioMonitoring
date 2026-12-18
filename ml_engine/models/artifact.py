"""Persistent, checksum-verified Phase 4 model artifacts.

Only locally created artifacts are loaded. ``FrozenModel`` keeps the fitted preprocessing pipeline and the
training-fold-fitted calibrator together so that inference repeats exactly the research transformations.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml_engine.config import PROJECT_ROOT
from ml_engine.evaluation.calibration import PlattCalibrator
from ml_engine.models.data import validate_feature_frame
from ml_engine.pipeline.io import sha256_file, utc_now, write_json

PHASE4_ARTIFACT_VERSION = "1.0.0"
PACKAGES = (
    "numpy",
    "pandas",
    "scikit-learn",
    "imbalanced-learn",
    "xgboost",
    "joblib",
    "shap",
    "lime",
)


def package_versions() -> dict[str, str]:
    result = {}
    for name in PACKAGES:
        try:
            result[name] = version(name)
        except PackageNotFoundError:
            result[name] = "not installed"
    return result


@dataclass(frozen=True)
class FrozenModel:
    """All state needed for reproducible, leakage-safe inference from a frozen experiment."""

    pipeline: Any
    feature_names: tuple[str, ...]
    threshold: float
    model_id: str
    pathway: str
    algorithm: str
    model_version: str = PHASE4_ARTIFACT_VERSION
    calibration: dict | None = None
    metadata: dict = field(default_factory=dict)

    def _calibrator(self) -> PlattCalibrator | None:
        if not self.calibration:
            return None
        if self.calibration.get("method") != "platt_logit":
            raise ValueError(f"unsupported calibration method: {self.calibration.get('method')!r}")
        return PlattCalibrator(a=float(self.calibration["a"]), b=float(self.calibration["b"]))

    def predict_probability(self, X) -> np.ndarray:
        """Positive-class MI probability, after the frozen training-only calibration."""
        if isinstance(X, pd.DataFrame):
            validate_feature_frame(X, self.feature_names)
        frame = pd.DataFrame(np.asarray(X, dtype=float), columns=list(self.feature_names))
        if frame.shape[1] != len(self.feature_names):
            raise ValueError(f"expected {len(self.feature_names)} features, got {frame.shape[1]}")
        probabilities = np.asarray(self.pipeline.predict_proba(frame)[:, 1], dtype=float)
        calibrator = self._calibrator()
        return calibrator.transform(probabilities) if calibrator else probabilities

    def predict_proba(self, X) -> np.ndarray:
        """scikit-learn-compatible two-column probabilities for LIME and research callbacks."""
        positive = self.predict_probability(X)
        return np.column_stack((1.0 - positive, positive))

    def predict(self, X) -> np.ndarray:
        return (self.predict_probability(X) >= self.threshold).astype(int)


def relative_artifact_path(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return path.name


def save_frozen_model(model: FrozenModel, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            joblib.dump(model, handle, compress=3)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def load_frozen_model(path: Path, expected_checksum: str | None = None) -> FrozenModel:
    """Load a trusted, locally created artifact and optionally verify its SHA-256."""
    path = Path(path)
    if expected_checksum is not None:
        actual = sha256_file(path)
        if actual != expected_checksum:
            raise ValueError(f"model checksum mismatch for {path.name}: {actual} != {expected_checksum}")
    model = joblib.load(path)
    if not isinstance(model, FrozenModel):
        raise TypeError(f"artifact is not a FrozenModel: {path}")
    if model.model_version != PHASE4_ARTIFACT_VERSION:
        raise ValueError(f"unsupported artifact version {model.model_version!r}")
    return model


def build_metadata(
    *,
    model: FrozenModel,
    algorithm: str,
    hyperparameters: dict,
    preprocessing: dict,
    training_folds: Sequence[int],
    cv_splits: int,
    search_iterations: int,
    validation_metrics: dict,
    dataset_version: str,
    schema_sha256: str,
    final_evaluation_metrics: dict | None = None,
) -> dict:
    return {
        "model_id": model.model_id,
        "algorithm": algorithm,
        "experimental_pathway": model.pathway,
        "model_version": model.model_version,
        "feature_schema": f"phase2-v1-{model.pathway}",
        "feature_schema_sha256": schema_sha256,
        "feature_count": len(model.feature_names),
        "feature_ordering": list(model.feature_names),
        "preprocessing_configuration": preprocessing,
        "training_dataset_version": dataset_version,
        "training_folds": list(training_folds),
        "cv_splits": int(cv_splits),
        "search_iterations": int(search_iterations),
        "hyperparameters": dict(hyperparameters),
        "classification_threshold": float(model.threshold),
        "calibration_method": model.calibration or {"method": "none"},
        "validation_metrics": dict(validation_metrics),
        "final_evaluation_metrics": final_evaluation_metrics,
        "package_versions": package_versions(),
        "created_at": utc_now(),
    }


def write_metadata(path: Path, metadata: dict) -> Path:
    return write_json(path, metadata)


def register_artifact(model_id: str, artifact: Path, metadata_path: Path, checksum: str) -> dict:
    return {
        "model_id": model_id,
        "artifact_path": relative_artifact_path(artifact),
        "metadata_path": relative_artifact_path(metadata_path),
        "artifact_sha256": checksum,
    }
