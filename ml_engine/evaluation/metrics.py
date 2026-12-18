"""Binary classification metrics computed from actual Phase 4 predictions.

``average_precision`` is scikit-learn's step-function AP; ``pr_auc`` is the trapezoidal area under the
precision-recall curve. They are reported separately as required by the evaluation protocol.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

POSITIVE_LABEL = 1


def _probability(y_score: np.ndarray) -> np.ndarray:
    scores = np.asarray(y_score, dtype=float)
    if not np.isfinite(scores).all():
        raise ValueError("probabilities must be finite")
    if scores.min() < 0 or scores.max() > 1:
        raise ValueError("probabilities must lie in [0, 1]")
    return scores


def predicted_labels(y_score: np.ndarray, threshold: float) -> np.ndarray:
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must lie in [0, 1]")
    return (_probability(y_score) >= threshold).astype(int)


def binary_metrics(y_true: np.ndarray, y_score: np.ndarray, threshold: float) -> dict:
    """Return all frozen metrics, counts and the threshold used for threshold-dependent values."""
    y = np.asarray(y_true, dtype=int)
    prob = _probability(y_score)
    pred = predicted_labels(prob, threshold)
    if not np.isin(y, (0, 1)).all():
        raise ValueError("y_true must contain only 0 and 1")
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()

    single_class = len(np.unique(y)) < 2
    roc_auc = float("nan") if single_class else float(roc_auc_score(y, prob))
    ap = float("nan") if single_class else float(average_precision_score(y, prob))
    if single_class:
        pr_auc = float("nan")
    else:
        precision, recall, _ = precision_recall_curve(y, prob)
        pr_auc = float(np.trapezoid(precision[::-1], recall[::-1]))

    return {
        "threshold": float(threshold),
        "n": int(len(y)),
        "positives": int((y == POSITIVE_LABEL).sum()),
        "negatives": int((y == 0).sum()),
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "accuracy": float(accuracy_score(y, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "sensitivity": float(recall_score(y, pred, zero_division=0)),
        "specificity": float(tn / (tn + fp)) if tn + fp else float("nan"),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": roc_auc,
        "average_precision": ap,
        "pr_auc": pr_auc,
        "npv": float(tn / (tn + fn)) if tn + fn else float("nan"),
        "false_positive_rate": float(fp / (fp + tn)) if fp + tn else float("nan"),
        "false_negative_rate": float(fn / (fn + tp)) if fn + tp else float("nan"),
        "mcc": float(matthews_corrcoef(y, pred)) if len(np.unique(pred)) > 1 else 0.0,
        "brier": float(brier_score_loss(y, prob)),
        "predicted_positive_rate": float(pred.mean()),
    }


def roc_curve_points(y_true: np.ndarray, y_score: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    from sklearn.metrics import roc_curve

    fpr, tpr, _ = roc_curve(np.asarray(y_true, dtype=int), _probability(y_score))
    return fpr, tpr


def precision_recall_points(y_true: np.ndarray, y_score: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    precision, recall, _ = precision_recall_curve(np.asarray(y_true, dtype=int), _probability(y_score))
    return precision, recall
