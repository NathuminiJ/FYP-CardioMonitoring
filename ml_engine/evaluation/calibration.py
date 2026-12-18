"""Probability calibration and reliability diagnostics fitted without touching validation or test rows."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss


def logit(probs: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(probs, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


@dataclass(frozen=True)
class PlattCalibrator:
    """Sigmoid recalibration ``sigmoid(a * logit(p) + b)``."""

    a: float
    b: float

    def transform(self, probs: np.ndarray) -> np.ndarray:
        z = self.a * logit(probs) + self.b
        return 1.0 / (1.0 + np.exp(-np.clip(z, -50, 50)))

    def as_dict(self) -> dict:
        return {"method": "platt_logit", "a": float(self.a), "b": float(self.b)}


def fit_platt(y_true: np.ndarray, probs: np.ndarray) -> PlattCalibrator:
    """Fit sigmoid calibration on out-of-fold training predictions only."""
    y = np.asarray(y_true, dtype=int)
    if len(np.unique(y)) < 2:
        raise ValueError("calibration requires two classes")
    features = logit(probs).reshape(-1, 1)
    model = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000, random_state=42)
    model.fit(features, y)
    return PlattCalibrator(a=float(model.coef_[0, 0]), b=float(model.intercept_[0]))


def reliability_curve(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> dict:
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    edges = np.linspace(0, 1, n_bins + 1)
    bin_ids = np.clip(np.digitize(p, edges[1:-1], right=False), 0, n_bins - 1)
    centers, observed, counts = [], [], []
    for i in range(n_bins):
        mask = bin_ids == i
        counts.append(int(mask.sum()))
        centers.append(float(p[mask].mean()) if mask.any() else float((edges[i] + edges[i + 1]) / 2))
        observed.append(float(y[mask].mean()) if mask.any() else np.nan)
    return {
        "bin_center": np.asarray(centers),
        "observed": np.asarray(observed),
        "count": np.asarray(counts),
        "edges": edges,
    }


def expected_calibration_error(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    curve = reliability_curve(y_true, probs, n_bins)
    n = len(y_true)
    if n == 0:
        return float("nan")
    weights = curve["count"] / n
    gaps = np.abs(curve["bin_center"] - curve["observed"])
    return float(np.nansum(weights * gaps))


def calibration_report(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> dict:
    """Intercept/slope, Brier score and ECE for a probability vector."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    features = logit(p).reshape(-1, 1)
    model = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000, random_state=42).fit(features, y)
    curve = reliability_curve(y, p, n_bins)
    return {
        "brier": float(brier_score_loss(y, p)),
        "ece": expected_calibration_error(y, p, n_bins),
        "intercept": float(model.intercept_[0]),
        "slope": float(model.coef_[0, 0]),
        "reliability": {
            "bin_center": curve["bin_center"].tolist(),
            "observed": curve["observed"].tolist(),
            "count": curve["count"].tolist(),
        },
    }
