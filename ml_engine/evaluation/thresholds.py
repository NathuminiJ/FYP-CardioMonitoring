"""Validation-only operating-threshold selection for the frozen Phase 4 protocol."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ml_engine.evaluation.metrics import binary_metrics

DEFAULT_RECALL_TARGET = 0.85
MIN_SPECIFICITY = 0.10
MAX_POSITIVE_RATE = 0.90


@dataclass(frozen=True)
class ThresholdSelection:
    threshold: float
    metrics: dict
    recall_target_met: bool
    n_candidates: int
    rule: str


def threshold_curve(y_true: np.ndarray, y_score: np.ndarray) -> dict:
    """Recall/specificity at every distinct observed score (validation data only)."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(y_score, dtype=float)
    thresholds = np.unique(np.concatenate(([0.0], p, [1.0])))
    positives = int((y == 1).sum())
    negatives = int((y == 0).sum())
    recall, specificity, positive_rate = [], [], []
    for threshold in thresholds:
        pred = p >= threshold
        tp = int((pred & (y == 1)).sum())
        tn = int((~pred & (y == 0)).sum())
        recall.append(tp / positives if positives else np.nan)
        specificity.append(tn / negatives if negatives else np.nan)
        positive_rate.append(float(pred.mean()))
    return {
        "threshold": thresholds,
        "recall": np.asarray(recall),
        "specificity": np.asarray(specificity),
        "positive_rate": np.asarray(positive_rate),
    }


def select_threshold(
    y_true: np.ndarray,
    y_score: np.ndarray,
    recall_target: float = DEFAULT_RECALL_TARGET,
    min_specificity: float = MIN_SPECIFICITY,
    max_positive_rate: float = MAX_POSITIVE_RATE,
) -> ThresholdSelection:
    """Maximise specificity subject to the recall target, excluding effectively all-positive classifiers.

    If no threshold reaches the recall target under the safety constraints, the least-bad constrained threshold is
    returned with ``recall_target_met=False`` rather than silently lowering the target.
    """
    curve = threshold_curve(y_true, y_score)
    valid = np.isfinite(curve["specificity"]) & (curve["specificity"] >= min_specificity)
    valid &= curve["positive_rate"] <= max_positive_rate
    if not valid.any():
        raise ValueError("no threshold satisfies the safety constraints")
    indices = np.flatnonzero(valid)
    meets = indices[curve["recall"][indices] >= recall_target]
    if meets.size:
        chosen = int(meets[np.argmax(curve["specificity"][meets])])
        rule = "max specificity subject to recall >= target, specificity >= 0.10 and positive rate <= 0.90"
    else:
        scores = curve["recall"][indices] + curve["specificity"][indices]
        chosen = int(indices[np.argmax(scores)])
        rule = "max recall + specificity under the same safety constraints; recall target not met"
    threshold = float(curve["threshold"][chosen])
    metrics = binary_metrics(np.asarray(y_true), np.asarray(y_score), threshold)
    return ThresholdSelection(
        threshold=threshold,
        metrics=metrics,
        recall_target_met=bool(metrics["recall"] >= recall_target),
        n_candidates=int(len(curve["threshold"])),
        rule=rule,
    )
