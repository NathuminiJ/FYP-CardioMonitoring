"""Spectral descriptors of one filtered ECG lead (Welch PSD, mV^2/Hz)."""

from __future__ import annotations

import math

import numpy as np
from scipy import signal

from ml_engine.config import FeatureConfig
from ml_engine.features.registry import _band_key


def spectral_keys(config: FeatureConfig) -> tuple[str, ...]:
    bands = [_band_key(low, high) for low, high in config.band_edges_hz]
    return (
        "dom_freq_hz",
        "spec_centroid_hz",
        "spec_entropy",
        "total_power_mv2",
        *(f"bp_{key}_mv2" for key in bands),
        *(f"rbp_{key}" for key in bands),
    )


def welch_psd(lead: np.ndarray, fs: float, nperseg: int) -> tuple[np.ndarray, np.ndarray]:
    values = np.asarray(lead, dtype=np.float64)
    values = values[np.isfinite(values)]
    segment = min(nperseg, values.size)
    return signal.welch(
        values, fs=fs, window="hann", nperseg=segment, noverlap=segment // 2, detrend="constant", scaling="density"
    )


def spectral_features(lead: np.ndarray, fs: float, config: FeatureConfig) -> dict[str, float]:
    keys = spectral_keys(config)
    finite = np.asarray(lead, dtype=np.float64)
    finite = finite[np.isfinite(finite)]
    if finite.size < 16:
        return dict.fromkeys(keys, math.nan)
    frequencies, psd = welch_psd(finite, fs, config.welch_nperseg)
    resolution = float(frequencies[1] - frequencies[0])
    low, high = config.spectral_range_hz
    in_range = (frequencies >= low) & (frequencies <= high)
    band_frequencies, band_psd = frequencies[in_range], psd[in_range]
    total = float(band_psd.sum() * resolution)
    result = dict.fromkeys(keys, math.nan)
    result["total_power_mv2"] = total
    if total <= 0 or not math.isfinite(total):
        return result
    weights = band_psd / band_psd.sum()
    result["dom_freq_hz"] = float(band_frequencies[int(np.argmax(band_psd))])
    result["spec_centroid_hz"] = float(np.sum(band_frequencies * weights))
    positive = weights[weights > 0]
    result["spec_entropy"] = float(-np.sum(positive * np.log(positive)) / math.log(weights.size))
    for band_low, band_high in config.band_edges_hz:
        upper = frequencies <= band_high if band_high >= high else frequencies < band_high
        power = float(psd[(frequencies >= band_low) & upper].sum() * resolution)
        key = _band_key(band_low, band_high)
        result[f"bp_{key}_mv2"] = power
        result[f"rbp_{key}"] = power / total
    return result
