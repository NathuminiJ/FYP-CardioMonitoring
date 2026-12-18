"""Phase 5 SHAP/LIME readiness built only from frozen Phase 4 training artifacts.

This module prepares reproducible background/prediction helpers. It deliberately does not generate explanations;
those claims belong to Phase 5 and must be validated there.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.models.artifact import FrozenModel
from ml_engine.models.data import PathwayData, load_pathway
from ml_engine.models.pipelines import transformed_feature_names
from ml_engine.pipeline.io import write_json, write_parquet

EXPLAINER_MAP = {
    "logistic_regression": {"shap": "LinearExplainer or KernelExplainer", "lime": "LimeTabularExplainer"},
    "random_forest": {"shap": "TreeExplainer", "lime": "LimeTabularExplainer"},
    "xgboost": {"shap": "TreeExplainer", "lime": "LimeTabularExplainer"},
    "mlp": {"shap": "KernelExplainer (global background required)", "lime": "LimeTabularExplainer"},
}


def lime_predict_fn(model: FrozenModel) -> Callable[[np.ndarray], np.ndarray]:
    """Return a LIME-compatible function mapping raw-feature matrices to MI class probabilities."""

    def predict(X: np.ndarray) -> np.ndarray:
        values = np.asarray(X, dtype=float)
        if values.ndim != 2 or values.shape[1] != len(model.feature_names):
            raise ValueError(f"expected shape (n, {len(model.feature_names)}), got {values.shape}")
        frame = pd.DataFrame(values, columns=list(model.feature_names))
        return model.predict_proba(frame)

    return predict


def select_training_background(
    data: PathwayData, n_background: int = 100, seed: int = 42
) -> tuple[pd.DataFrame, np.ndarray]:
    """Seeded sample of training records only, sorted by ECG identifier for reproducibility."""
    rng = np.random.default_rng(seed)
    n = min(int(n_background), len(data.X))
    chosen = np.sort(rng.choice(len(data.X), size=n, replace=False))
    background = data.X.iloc[chosen].reset_index(drop=True).copy()
    background.insert(0, "ecg_id", data.ecg_ids[chosen])
    return background, data.ecg_ids[chosen]


def missing_indicators(model: FrozenModel) -> list[str]:
    names = transformed_feature_names(model.pipeline, model.feature_names)
    return [name for name in names if "missing" in str(name).lower()]


def build_readiness(
    *,
    pathway: str,
    model: FrozenModel,
    algorithm: str,
    output_dir: Path,
    n_background: int = 100,
    seed: int = 42,
) -> dict:
    """Write a training-only background sample and return a JSON-serialisable readiness record."""
    output_dir.mkdir(parents=True, exist_ok=True)
    train = load_pathway(pathway, partitions=("train",))
    background, ecg_ids = select_training_background(train, n_background=n_background, seed=seed)
    background_path = output_dir / f"background_{pathway}.parquet"
    write_parquet(background, background_path)
    transformed = transformed_feature_names(model.pipeline, model.feature_names)
    return {
        "pathway": pathway,
        "model_id": model.model_id,
        "algorithm": algorithm,
        "positive_class": "primary_mi_vs_rest_label == 1",
        "raw_feature_names": list(model.feature_names),
        "transformed_feature_names": transformed,
        "missingness_indicators": missing_indicators(model),
        "background_source": "training folds 1-8 only (never validation or test)",
        "background_selection": f"seeded numpy default_rng({seed}) without replacement, sorted by ecg_id",
        "background_size": len(background),
        "background_ecg_ids": [int(value) for value in ecg_ids],
        "background_path": str(background_path),
        "suitable_explainers": EXPLAINER_MAP.get(
            algorithm, {"shap": "KernelExplainer", "lime": "LimeTabularExplainer"}
        ),
        "lime_prediction_function": "ml_engine.explainability.readiness.lime_predict_fn(model)",
        "notes": [
            "Explanations are Phase 5 work; this record establishes reproducibility only.",
            "Positive-class probabilities are calibrated only when the frozen artifact declares a calibration method.",
            "No diagnostic or future-outcome probability is implied by a SHAP or LIME attribution.",
        ],
    }


def write_readiness(path: Path, readiness: dict) -> Path:
    return write_json(path, readiness)
