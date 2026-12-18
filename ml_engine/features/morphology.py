"""Median-beat morphology features (second, separately cached extraction stage).

Method (documented in ``documentation/architecture/feature-engineering.md``):

1. Complete beats from -250 to +550 ms around each R peak are stacked and their sample-wise median forms a
   template. At least three complete beats are required and the median correlation between the beats and the
   template must be >= 0.7; otherwise the lead's morphology is reported as missing rather than estimated.
2. QRS onset and offset are found on the template where the smoothed slope falls below ``qrs_slope_fraction``
   (8 %, selected on training records against the PTB-XL+ 12SL QRS duration) of its maximum within +/-80 ms of
   the R peak (search bounded to -120/+160 ms). Pathway A uses the spatial velocity of the eight independent
   leads (I, II, V1-V6); Pathway B uses the single lead's slope. If the resulting QRS duration is implausible
   (outside 40-200 ms) the delineation is rejected and every per-lead measurement is reported as missing,
   because all of them are referenced to these boundaries.
3. The isoelectric reference is the mean of the flattest 30-ms window in the 80 ms before QRS onset (PR segment).
4. Q, R and S amplitudes, the J point (QRS offset), J + 60 ms, the T-wave peak (search window J + 80 ms to
   min(J + 450 ms, J + 0.6 RR)) and the T-wave end (tangent to the steepest descending limb intersecting the
   baseline) are measured relative to that reference.

At 100 Hz each sample is 10 ms, so every boundary has about +/-10 ms resolution. Values outside plausible ranges
(QRS 40-200 ms, QT 200-700 ms) are set to missing rather than clipped.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ml_engine.config import FeatureConfig

MORPH_LEAD_KEYS = ("q_amp_mv", "q_dur_ms", "r_amp_mv", "s_amp_mv", "st_j0_mv", "st_j60_mv", "t_amp_mv", "p_amp_mv")
MORPH_GLOBAL_KEYS = ("qrs_dur_ms", "qt_ms", "qtc_bazett_ms", "qtc_fridericia_ms")
VELOCITY_LEADS = ("I", "II", "V1", "V2", "V3", "V4", "V5", "V6")
QRS_PLAUSIBLE_MS = (40.0, 200.0)
QT_PLAUSIBLE_MS = (200.0, 700.0)
QRS_CORE_S = 0.08
QRS_SEARCH_BEFORE_S = 0.12
QRS_SEARCH_AFTER_S = 0.16
P_WINDOW_S = (0.25, 0.03)


@dataclass
class BeatTemplates:
    templates: np.ndarray  # (n_leads, length), NaN rows where no template could be formed
    complete_beats: int
    correlation: np.ndarray  # (n_leads,) median beat-template correlation
    reliable: np.ndarray  # (n_leads,) bool
    center: int  # index of the R peak in the template
    status: str


@dataclass
class Delineation:
    onset: int
    offset: int
    status: str
    threshold: float = math.nan  # slope threshold used to find the boundaries (reported, not a feature)


def build_templates(
    signals: np.ndarray, peaks: np.ndarray, fs: float, config: FeatureConfig, usable: Sequence[bool] | None = None
) -> BeatTemplates:
    data = np.asarray(signals, dtype=np.float64)
    if data.ndim == 1:
        data = data[:, None]
    n_samples, n_leads = data.shape
    pre = int(round(config.beat_window_pre_s * fs))
    post = int(round(config.beat_window_post_s * fs))
    length = pre + post + 1
    usable_mask = np.ones(n_leads, dtype=bool) if usable is None else np.asarray(usable, dtype=bool)
    peaks = np.asarray(peaks, dtype=int)
    complete = peaks[(peaks - pre >= 0) & (peaks + post <= n_samples - 1)]
    templates = np.full((n_leads, length), np.nan)
    correlation = np.full(n_leads, np.nan)
    if complete.size < config.min_beats_for_template:
        return BeatTemplates(
            templates, int(complete.size), correlation, np.zeros(n_leads, bool), pre, "too_few_complete_beats"
        )
    index = complete[:, None] + np.arange(-pre, post + 1)[None, :]
    beats = np.transpose(data[index, :], (2, 0, 1))  # (n_leads, n_beats, length)
    for lead in range(n_leads):
        if not usable_mask[lead]:
            continue
        lead_beats = beats[lead]
        lead_beats = lead_beats[np.isfinite(lead_beats).all(axis=1)]
        if lead_beats.shape[0] < config.min_beats_for_template:
            continue
        template = np.median(lead_beats, axis=0)
        centred = lead_beats - lead_beats.mean(axis=1, keepdims=True)
        template_centred = template - template.mean()
        denominator = np.linalg.norm(centred, axis=1) * np.linalg.norm(template_centred)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(denominator > 0, centred @ template_centred / denominator, np.nan)
        templates[lead] = template
        correlation[lead] = float(np.nanmedian(r)) if np.isfinite(r).any() else math.nan
    reliable = usable_mask & np.isfinite(correlation) & (correlation >= config.min_template_correlation)
    status = "ok" if reliable.any() else "no_reliable_template"
    return BeatTemplates(templates, int(complete.size), correlation, reliable, pre, status)


def spatial_velocity(templates: np.ndarray) -> np.ndarray:
    """Three-point smoothed spatial velocity (mV/sample) of aligned templates (one row per lead)."""
    data = np.atleast_2d(np.asarray(templates, dtype=np.float64))
    derivative = np.zeros_like(data)
    derivative[:, 1:-1] = (data[:, 2:] - data[:, :-2]) / 2.0
    velocity = np.sqrt(np.sum(derivative**2, axis=0))
    return np.convolve(velocity, np.ones(3) / 3.0, mode="same")


def qrs_boundaries(templates: np.ndarray, center: int, fs: float, config: FeatureConfig) -> Delineation:
    """QRS onset/offset indices on aligned templates using the smoothed (spatial) slope."""
    length = np.atleast_2d(templates).shape[1]
    smooth = spatial_velocity(templates)
    core = int(round(QRS_CORE_S * fs))
    core_low, core_high = max(1, center - core), min(length - 2, center + core)
    peak = core_low + int(np.argmax(smooth[core_low : core_high + 1]))
    maximum = smooth[peak]
    if not math.isfinite(maximum) or maximum <= 0:
        return Delineation(-1, -1, "no_qrs_slope")
    threshold = config.qrs_slope_fraction * maximum
    low_bound = max(1, center - int(round(QRS_SEARCH_BEFORE_S * fs)))
    high_bound = min(length - 2, center + int(round(QRS_SEARCH_AFTER_S * fs)))
    onset = peak
    while onset - 1 >= low_bound and smooth[onset - 1] >= threshold:
        onset -= 1
    offset = peak
    while offset + 1 <= high_bound and smooth[offset + 1] >= threshold:
        offset += 1
    status = "boundary_clipped" if onset == low_bound or offset == high_bound else "ok"
    return Delineation(onset, offset, status, threshold)


def pr_baseline_window(template: np.ndarray, onset: int, fs: float, config: FeatureConfig) -> tuple[int, int] | None:
    """Start and (exclusive) stop index of the flattest ``pr_flat_width_s`` window within ``pr_search_s`` before
    QRS onset, or ``None`` when the PR segment is too short or not finite."""
    width = max(2, int(round(config.pr_flat_width_s * fs)))
    start = max(0, onset - int(round(config.pr_search_s * fs)))
    segment = np.asarray(template[start:onset], dtype=np.float64)
    if segment.size < width or not np.isfinite(segment).all():
        return None
    ranges = np.ptp(sliding_window_view(segment, width), axis=1)
    best = int(np.flatnonzero(ranges == ranges.min())[-1])  # ties: the window closest to QRS onset
    return start + best, start + best + width


def pr_baseline(template: np.ndarray, onset: int, fs: float, config: FeatureConfig) -> float:
    """Isoelectric reference: mean of the flattest PR-segment window (NaN when it cannot be measured)."""
    window = pr_baseline_window(template, onset, fs, config)
    if window is None:
        return math.nan
    return float(np.asarray(template[window[0] : window[1]], dtype=np.float64).mean())


def _zero_crossing(values: np.ndarray, start: int, stop: int) -> float:
    """First upward crossing of zero in ``values[start:stop + 1]`` with linear interpolation (NaN if none)."""
    for index in range(max(start, 1), stop + 1):
        if values[index] >= 0 > values[index - 1]:
            return (index - 1) + (0.0 - values[index - 1]) / (values[index] - values[index - 1])
    return math.nan


def lead_morphology(
    template: np.ndarray, delineation: Delineation, center: int, rr_s: float, fs: float, config: FeatureConfig
) -> tuple[dict[str, float], float]:
    """Per-lead morphology features and the T-wave end index (NaN when not measurable)."""
    result = dict.fromkeys(MORPH_LEAD_KEYS, math.nan)
    onset, offset = delineation.onset, delineation.offset
    baseline = pr_baseline(template, onset, fs, config)
    if not math.isfinite(baseline):
        return result, math.nan
    relative = np.asarray(template, dtype=np.float64) - baseline
    qrs = relative[onset : offset + 1]
    threshold = config.q_wave_threshold_mv
    result["r_amp_mv"] = max(0.0, float(qrs.max()))
    if result["r_amp_mv"] >= threshold:
        r_index = int(np.argmax(qrs))
        before, after = qrs[:r_index], qrs[r_index + 1 :]
        result["q_amp_mv"] = min(0.0, float(before.min())) if before.size else 0.0
        result["s_amp_mv"] = min(0.0, float(after.min())) if after.size else 0.0
        q_stop = r_index
    else:  # QS complex: the whole negative complex is the Q wave
        result["q_amp_mv"] = min(0.0, float(qrs.min()))
        result["s_amp_mv"] = 0.0
        q_stop = qrs.size - 1
    result["q_dur_ms"] = 0.0
    if result["q_amp_mv"] <= -threshold:
        nadir = int(np.argmin(qrs[: q_stop + 1]))
        crossing = _zero_crossing(qrs, nadir + 1, q_stop)
        result["q_dur_ms"] = (crossing if math.isfinite(crossing) else float(q_stop)) / fs * 1000.0

    result["st_j0_mv"] = float(relative[offset])
    j60 = offset + int(round(config.st_offset_s * fs))
    if j60 < relative.size:
        result["st_j60_mv"] = float(relative[j60])

    t_end = math.nan
    limit = relative.size - 1
    t_start = offset + int(round(config.t_search_start_s * fs))
    t_stop = offset + int(round(config.t_search_stop_s * fs))
    if math.isfinite(rr_s):
        t_stop = min(t_stop, offset + int(math.floor(config.t_search_rr_fraction * rr_s * fs)))
    t_stop = min(t_stop, limit)
    if t_stop - t_start >= 4:
        segment = relative[t_start : t_stop + 1]
        peak = int(np.argmax(np.abs(segment)))
        result["t_amp_mv"] = float(segment[peak])
        if abs(result["t_amp_mv"]) >= config.t_min_amplitude_mv and peak < segment.size - 2:
            gradient = np.gradient(segment)
            sign = 1.0 if result["t_amp_mv"] > 0 else -1.0
            steepest = peak + 1 + int(np.argmax(-sign * gradient[peak + 1 :]))
            slope = gradient[steepest]
            if -sign * slope > 0:
                crossing = steepest - segment[steepest] / slope
                end = t_start + crossing
                if crossing > peak and end <= limit:
                    t_end = float(end)

    p_low = max(0, onset - int(round(P_WINDOW_S[0] * fs)))
    p_high = onset - int(round(P_WINDOW_S[1] * fs))
    if p_high - p_low >= 3:
        segment = relative[p_low : p_high + 1]
        result["p_amp_mv"] = float(segment[int(np.argmax(np.abs(segment)))])
    return result, t_end


def morphology_features(
    signals: np.ndarray,
    leads: Sequence[str],
    usable: Sequence[bool],
    peaks: np.ndarray,
    rr_s: float,
    fs: float,
    config: FeatureConfig,
    velocity_leads: Sequence[str] = VELOCITY_LEADS,
) -> tuple[dict[str, dict[str, float]], dict[str, float], dict[str, object]]:
    """Morphology for every lead plus global QRS/QT measures and an information (confidence) record."""
    leads = list(leads)
    per_lead = {lead: dict.fromkeys(MORPH_LEAD_KEYS, math.nan) for lead in leads}
    global_features = dict.fromkeys(MORPH_GLOBAL_KEYS, math.nan)
    templates = build_templates(signals, peaks, fs, config, usable)
    info: dict[str, object] = {
        "status": templates.status,
        "qrs_status": None,
        "complete_beats": templates.complete_beats,
        "reliable_leads": int(templates.reliable.sum()),
        "qt_leads": 0,
        "template_corr": dict(zip(leads, templates.correlation.tolist(), strict=True)),
    }
    if templates.status != "ok":
        return per_lead, global_features, info
    reliable = [index for index, lead in enumerate(leads) if templates.reliable[index]]
    velocity = [index for index in reliable if leads[index] in velocity_leads]
    if len(velocity) < min(3, len(velocity_leads)):
        velocity = reliable
    delineation = qrs_boundaries(templates.templates[velocity], templates.center, fs, config)
    info["qrs_status"] = delineation.status
    if delineation.status == "no_qrs_slope":
        info["status"] = "qrs_not_located"
        return per_lead, global_features, info
    qrs_ms = (delineation.offset - delineation.onset) / fs * 1000.0
    if not QRS_PLAUSIBLE_MS[0] <= qrs_ms <= QRS_PLAUSIBLE_MS[1]:
        # Every per-lead measure (PR baseline, Q, R, S, J point, ST, T) is referenced to these boundaries, so an
        # implausible QRS duration means none of them can be trusted.
        info["status"] = "qrs_implausible"
        return per_lead, global_features, info
    global_features["qrs_dur_ms"] = qrs_ms
    qt_values = []
    for index in reliable:
        features, t_end = lead_morphology(templates.templates[index], delineation, templates.center, rr_s, fs, config)
        per_lead[leads[index]] = features
        if math.isfinite(t_end):
            qt_values.append((t_end - delineation.onset) / fs * 1000.0)
    info["qt_leads"] = len(qt_values)
    if qt_values:
        qt = float(np.median(qt_values))
        if QT_PLAUSIBLE_MS[0] <= qt <= QT_PLAUSIBLE_MS[1]:
            global_features["qt_ms"] = qt
            if math.isfinite(rr_s) and rr_s > 0:
                global_features["qtc_bazett_ms"] = qt / math.sqrt(rr_s)
                global_features["qtc_fridericia_ms"] = qt / rr_s ** (1.0 / 3.0)
    return per_lead, global_features, info
