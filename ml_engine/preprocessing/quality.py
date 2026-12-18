"""Signal-quality assessment (method identifier ``ptbxl_offline_sqi_v2``).

v2 keeps every v1 rule; only its beat-derived inputs changed, because R peaks are now detected in each lead's
dominant-deflection polarity (``ml_engine.preprocessing.rpeaks``, TDR-032).

Each lead is assessed independently and receives

* descriptive metrics (always reported);
* *hard failures*: technical faults that make the lead unusable (too many missing samples, a flat or disconnected
  lead, saturation, no measurable signal);
* *soft flags*: indicators of degraded quality (baseline wander, high-frequency noise, low QRS-band power, detector
  disagreement, implausible beat intervals, too few beats, excessive amplitude, clipping plateaus, short flat runs).

Lead class: ``unusable`` (any hard failure), ``good`` (no soft flag), ``acceptable`` (one), ``poor`` (two or more).
Only hard failures can exclude data. Kurtosis (kSQI) and skewness (sSQI) are reported but deliberately not used as
flags, because wide QRS complexes, large T waves and other genuine abnormalities change them. Quality must not be
confused with abnormality.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy import signal, stats

from ml_engine.config import QualityConfig
from ml_engine.preprocessing.rpeaks import beat_agreement

QUALITY_METHOD = "ptbxl_offline_sqi_v2"
LEAD_CLASSES = ("good", "acceptable", "poor", "unusable")
HARD_FAILURES = ("missing_samples", "flat_lead", "saturation", "negligible_amplitude")
SOFT_FLAGS = (
    "baseline_wander",
    "high_frequency_noise",
    "low_qrs_band_power",
    "beat_detector_disagreement",
    "implausible_rr",
    "insufficient_beats",
    "excessive_amplitude",
    "clipping",
    "saturated_samples",
    "flatline_segment",
)
LEAD_METRICS = (
    "nonfinite_frac",
    "flat_max_s",
    "saturation_frac",
    "clip_max_run",
    "max_abs_mv",
    "robust_range_mv",
    "bas_sqi",
    "p_sqi",
    "hf_ratio",
    "k_sqi",
    "s_sqi",
    "b_sqi",
    "n_beats",
    "rr_implausible_frac",
)


@dataclass
class LeadQuality:
    lead: str
    metrics: dict[str, float]
    failures: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def quality_class(self) -> str:
        if self.failures:
            return "unusable"
        return ("good", "acceptable")[len(self.flags)] if len(self.flags) < 2 else "poor"

    @property
    def usable(self) -> bool:
        return not self.failures


def longest_run(mask: np.ndarray) -> int:
    """Length of the longest run of ``True`` values."""
    if mask.size == 0 or not mask.any():
        return 0
    padded = np.concatenate([[0], mask.astype(np.int8), [0]])
    edges = np.flatnonzero(np.diff(padded))
    return int((edges[1::2] - edges[::2]).max())


def flat_run_seconds(raw: np.ndarray, fs: float, delta_mv: float) -> float:
    """Longest stretch in which consecutive samples differ by at most ``delta_mv`` (one quantisation step)."""
    finite = raw[np.isfinite(raw)]
    if finite.size < 2:
        return finite.size / fs
    run = longest_run(np.abs(np.diff(finite)) <= delta_mv + 1e-12)
    return (run + 1) / fs if run else 0.0


def band_power_ratio(
    frequencies: np.ndarray, psd: np.ndarray, band: Sequence[float], reference: Sequence[float]
) -> float:
    numerator = psd[(frequencies >= band[0]) & (frequencies <= band[1])].sum()
    denominator = psd[(frequencies >= reference[0]) & (frequencies <= reference[1])].sum()
    return float(numerator / denominator) if denominator > 0 else math.nan


def assess_lead(
    lead: str,
    raw: np.ndarray,
    filtered: np.ndarray,
    fs: float,
    primary_peaks: np.ndarray,
    secondary_peaks: np.ndarray,
    config: QualityConfig,
) -> LeadQuality:
    """Quality metrics, failures and flags for one lead (``raw`` and ``filtered`` in mV)."""
    raw = np.asarray(raw, dtype=np.float64)
    filtered = np.asarray(filtered, dtype=np.float64)
    n = raw.size
    finite = np.isfinite(raw)
    metrics: dict[str, float] = dict.fromkeys(LEAD_METRICS, math.nan)
    metrics["nonfinite_frac"] = float(1 - finite.mean()) if n else 1.0
    failures: list[str] = []
    flags: list[str] = []
    if metrics["nonfinite_frac"] > config.max_missing_fraction or not np.isfinite(filtered).any():
        failures.append("missing_samples")
        return LeadQuality(lead, metrics, failures, flags)

    values = raw[finite]
    filt = filtered[np.isfinite(filtered)]
    metrics["flat_max_s"] = flat_run_seconds(raw, fs, config.flat_delta_mv)
    metrics["saturation_frac"] = float(np.mean(np.abs(values) >= config.saturation_abs_mv))
    at_top = np.abs(raw - np.nanmax(raw)) <= config.clipping_tolerance_mv
    at_bottom = np.abs(raw - np.nanmin(raw)) <= config.clipping_tolerance_mv
    metrics["clip_max_run"] = float(max(longest_run(at_top), longest_run(at_bottom)))
    metrics["max_abs_mv"] = float(np.max(np.abs(filt)))
    metrics["robust_range_mv"] = float(np.percentile(filt, 99) - np.percentile(filt, 1))
    metrics["k_sqi"] = float(stats.kurtosis(filt, fisher=False))
    metrics["s_sqi"] = float(stats.skew(filt))

    if metrics["flat_max_s"] >= config.flatline_hard_s:
        failures.append("flat_lead")
    if metrics["saturation_frac"] >= config.saturation_hard_fraction:
        failures.append("saturation")
    if metrics["robust_range_mv"] < config.negligible_amplitude_mv:
        failures.append("negligible_amplitude")

    centred = values - values.mean()
    nperseg = min(config.welch_nperseg, centred.size)
    frequencies, psd = signal.welch(centred, fs=fs, window="hann", nperseg=nperseg, noverlap=nperseg // 2)
    metrics["bas_sqi"] = 1.0 - band_power_ratio(
        frequencies, psd, config.baseline_band_hz, config.baseline_reference_band_hz
    )
    metrics["p_sqi"] = band_power_ratio(frequencies, psd, config.qrs_band_hz, config.qrs_reference_band_hz)
    metrics["hf_ratio"] = band_power_ratio(frequencies, psd, config.hf_band_hz, config.hf_reference_band_hz)

    metrics["n_beats"] = float(primary_peaks.size)
    rr = np.diff(np.sort(primary_peaks)) / fs
    if rr.size:
        metrics["rr_implausible_frac"] = float(np.mean((rr < config.rr_min_s) | (rr > config.rr_max_s)))
    edge = int(round(config.b_sqi_edge_s * fs))
    first = primary_peaks[(primary_peaks >= edge) & (primary_peaks < n - edge)]
    second = secondary_peaks[(secondary_peaks >= edge) & (secondary_peaks < n - edge)]
    metrics["b_sqi"] = beat_agreement(first, second, fs, config.beat_match_tolerance_s)

    if metrics["bas_sqi"] < config.bas_sqi_min:
        flags.append("baseline_wander")
    if metrics["hf_ratio"] > config.hf_ratio_max:
        flags.append("high_frequency_noise")
    if metrics["p_sqi"] < config.p_sqi_min:
        flags.append("low_qrs_band_power")
    if not metrics["b_sqi"] >= config.b_sqi_min:
        flags.append("beat_detector_disagreement")
    if metrics["rr_implausible_frac"] > config.implausible_rr_fraction_max:
        flags.append("implausible_rr")
    if primary_peaks.size < config.min_beats:
        flags.append("insufficient_beats")
    if metrics["max_abs_mv"] > config.excessive_amplitude_mv:
        flags.append("excessive_amplitude")
    if metrics["clip_max_run"] >= config.clipping_plateau_samples:
        flags.append("clipping")
    if 0 < metrics["saturation_frac"] < config.saturation_hard_fraction:
        flags.append("saturated_samples")
    if config.flatline_soft_s <= metrics["flat_max_s"] < config.flatline_hard_s:
        flags.append("flatline_segment")
    return LeadQuality(lead, metrics, failures, flags)


def record_class_multilead(lead_qualities: Sequence[LeadQuality], config: QualityConfig) -> str:
    """Pathway A record class from the lead classes."""
    classes = [quality.quality_class for quality in lead_qualities]
    if classes.count("unusable") >= config.unusable_leads_for_record_exclusion:
        return "unusable"
    if classes.count("good") >= config.good_leads_for_good_record:
        return "good"
    if classes.count("good") + classes.count("acceptable") >= config.good_leads_for_good_record:
        return "acceptable"
    return "poor"


def quality_columns(lead_qualities: Sequence[LeadQuality]) -> dict[str, object]:
    """Flatten lead qualities into ``sqi__{LEAD}__{metric}`` columns."""
    columns: dict[str, object] = {}
    for quality in lead_qualities:
        prefix = f"sqi__{quality.lead}__"
        for name in LEAD_METRICS:
            columns[prefix + name] = quality.metrics.get(name, math.nan)
        columns[prefix + "class"] = quality.quality_class
        columns[prefix + "failures"] = "|".join(quality.failures)
        columns[prefix + "flags"] = "|".join(quality.flags)
    return columns
