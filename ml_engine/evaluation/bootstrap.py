"""Patient-clustered bootstrap confidence intervals.

Multiple ECG recordings from one patient are not independent. Each resample therefore draws patients with
replacement and keeps every record belonging to a sampled patient. One-class resamples are retained as missing and
excluded from the percentile calculation rather than being assigned a misleading metric value.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from ml_engine.evaluation.metrics import binary_metrics

DEFAULT_METRICS = ("roc_auc", "recall", "specificity", "f1", "average_precision")


def patient_index(patient_ids: np.ndarray) -> dict[str, np.ndarray]:
    table = np.asarray(patient_ids)
    return {patient: np.flatnonzero(table == patient) for patient in np.unique(table)}


def resample_indices(patient_ids: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    groups = patient_index(patient_ids)
    patients = np.array(list(groups), dtype=object)
    drawn = rng.choice(patients, size=len(patients), replace=True)
    return np.concatenate([groups[patient] for patient in drawn])


def bootstrap_metrics(
    y_true: np.ndarray,
    y_score: np.ndarray,
    patient_ids: np.ndarray,
    threshold: float,
    n_boot: int = 200,
    seed: int = 42,
    metrics: Iterable[str] = DEFAULT_METRICS,
) -> dict:
    """Return point estimates and 95% patient-clustered percentile intervals."""
    names = tuple(metrics)
    y = np.asarray(y_true)
    score = np.asarray(y_score, dtype=float)
    patients = np.asarray(patient_ids)
    point = binary_metrics(y, score, threshold)
    rng = np.random.default_rng(seed)
    draws: dict[str, list[float]] = {name: [] for name in names}
    for _ in range(n_boot):
        idx = resample_indices(patients, rng)
        if len(np.unique(y[idx])) < 2:
            for name in names:
                draws[name].append(np.nan)
            continue
        sample = binary_metrics(y[idx], score[idx], threshold)
        for name in names:
            draws[name].append(sample[name])
    result = {}
    for name in names:
        values = np.asarray(draws[name], dtype=float)
        finite = values[np.isfinite(values)]
        result[name] = {
            "point": float(point[name]),
            "ci_low": float(np.percentile(finite, 2.5)) if finite.size else float("nan"),
            "ci_high": float(np.percentile(finite, 97.5)) if finite.size else float("nan"),
            "n_valid": int(finite.size),
            "n_boot": int(n_boot),
            "method": "patient-clustered percentile bootstrap",
            "seed": int(seed),
        }
    return result


def paired_bootstrap_differences(
    y_true: np.ndarray,
    score_a: np.ndarray,
    score_b: np.ndarray,
    patient_ids: np.ndarray,
    threshold_a: float,
    threshold_b: float,
    n_boot: int = 200,
    seed: int = 42,
    metrics: Iterable[str] = DEFAULT_METRICS,
) -> dict:
    """Paired patient-clustered intervals for ``metric(a) - metric(b)`` on identical records."""
    names = tuple(metrics)
    y = np.asarray(y_true)
    a = np.asarray(score_a, dtype=float)
    b = np.asarray(score_b, dtype=float)
    patients = np.asarray(patient_ids)
    if len(y) != len(a) or len(y) != len(b):
        raise ValueError("paired comparison requires identical record counts")
    if not np.array_equal(patients, np.asarray(patient_ids)):
        raise ValueError("patient order mismatch")
    point_a = binary_metrics(y, a, threshold_a)
    point_b = binary_metrics(y, b, threshold_b)
    rng = np.random.default_rng(seed)
    draws: dict[str, list[float]] = {name: [] for name in names}
    for _ in range(n_boot):
        idx = resample_indices(patients, rng)
        if len(np.unique(y[idx])) < 2:
            for name in names:
                draws[name].append(np.nan)
            continue
        ma = binary_metrics(y[idx], a[idx], threshold_a)
        mb = binary_metrics(y[idx], b[idx], threshold_b)
        for name in names:
            value = ma[name] - mb[name]
            draws[name].append(value if np.isfinite(value) else np.nan)
    result = {}
    for name in names:
        values = np.asarray(draws[name], dtype=float)
        finite = values[np.isfinite(values)]
        result[name] = {
            "point": float(point_a[name] - point_b[name]),
            "ci_low": float(np.percentile(finite, 2.5)) if finite.size else float("nan"),
            "ci_high": float(np.percentile(finite, 97.5)) if finite.size else float("nan"),
            "n_valid": int(finite.size),
            "n_boot": int(n_boot),
            "method": "paired patient-clustered percentile bootstrap",
            "seed": int(seed),
        }
    return result
