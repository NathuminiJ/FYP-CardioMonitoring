"""Time-domain amplitude statistics of one filtered ECG lead (values in mV)."""

from __future__ import annotations

import math
import warnings

import numpy as np
from scipy import stats

TIME_DOMAIN_KEYS = (
    "mean_mv",
    "std_mv",
    "median_mv",
    "min_mv",
    "max_mv",
    "ptp_mv",
    "rms_mv",
    "skewness",
    "kurtosis",
    "energy_mv2s",
    "iqr_mv",
    "mad_mv",
    "p05_mv",
    "p95_mv",
)


def time_domain_features(lead: np.ndarray, fs: float) -> dict[str, float]:
    values = np.asarray(lead, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size < 2:
        return dict.fromkeys(TIME_DOMAIN_KEYS, math.nan)
    p05, p25, p50, p75, p95 = np.percentile(values, [5, 25, 50, 75, 95])
    spread = float(values.std(ddof=1))
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        skewness = float(stats.skew(values)) if spread > 0 else math.nan
        kurtosis = float(stats.kurtosis(values, fisher=True)) if spread > 0 else math.nan
    return {
        "mean_mv": float(values.mean()),
        "std_mv": spread,
        "median_mv": float(p50),
        "min_mv": float(values.min()),
        "max_mv": float(values.max()),
        "ptp_mv": float(values.max() - values.min()),
        "rms_mv": float(np.sqrt(np.mean(values**2))),
        "skewness": skewness,
        "kurtosis": kurtosis,
        "energy_mv2s": float(np.sum(values**2) / fs),
        "iqr_mv": float(p75 - p25),
        "mad_mv": float(np.median(np.abs(values - p50))),
        "p05_mv": float(p05),
        "p95_mv": float(p95),
    }
