"""Rhythm features from R-peak positions (ultra-short, 10-s records).

Only plausible RR intervals (0.25-2.0 s by default) are used, and successive differences are computed only between
two adjacent plausible intervals. With too few intervals the features are ``NaN`` rather than estimated.
"""

from __future__ import annotations

import math

import numpy as np

from ml_engine.config import FeatureConfig

RHYTHM_KEYS = (
    "rpeak_count",
    "hr_bpm",
    "rr_mean_ms",
    "rr_median_ms",
    "rr_min_ms",
    "rr_max_ms",
    "sdnn_ms",
    "rmssd_ms",
    "rr_cv",
)


def rr_intervals(peaks: np.ndarray, fs: float, rr_min_s: float, rr_max_s: float) -> tuple[np.ndarray, np.ndarray]:
    """RR intervals in seconds and a mask of plausible intervals."""
    ordered = np.sort(np.asarray(peaks, dtype=float))
    rr = np.diff(ordered) / fs
    return rr, (rr >= rr_min_s) & (rr <= rr_max_s)


def median_rr_s(peaks: np.ndarray, fs: float, config: FeatureConfig, rr_min_s: float, rr_max_s: float) -> float:
    rr, plausible = rr_intervals(peaks, fs, rr_min_s, rr_max_s)
    valid = rr[plausible]
    return float(np.median(valid)) if valid.size >= config.min_rr_for_basic else math.nan


def rhythm_features(
    peaks: np.ndarray, fs: float, config: FeatureConfig, rr_min_s: float = 0.25, rr_max_s: float = 2.0
) -> dict[str, float]:
    result = dict.fromkeys(RHYTHM_KEYS, math.nan)
    result["rpeak_count"] = float(np.asarray(peaks).size)
    rr, plausible = rr_intervals(peaks, fs, rr_min_s, rr_max_s)
    valid_ms = rr[plausible] * 1000.0
    if valid_ms.size >= config.min_rr_for_basic:
        median = float(np.median(valid_ms))
        result.update(
            hr_bpm=60000.0 / median,
            rr_mean_ms=float(valid_ms.mean()),
            rr_median_ms=median,
            rr_min_ms=float(valid_ms.min()),
            rr_max_ms=float(valid_ms.max()),
        )
    if valid_ms.size >= config.min_rr_for_variability:
        sdnn = float(valid_ms.std(ddof=1))
        result["sdnn_ms"] = sdnn
        result["rr_cv"] = sdnn / float(valid_ms.mean())
        adjacent = plausible[:-1] & plausible[1:]
        successive = np.diff(rr * 1000.0)[adjacent]
        if successive.size >= config.min_rr_for_variability - 1:
            result["rmssd_ms"] = float(np.sqrt(np.mean(successive**2)))
    return result
