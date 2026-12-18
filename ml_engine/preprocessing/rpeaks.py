"""R-peak detection (NeuroKit2 detectors only; NeuroKit2's ``ecg_clean`` is not used).

* Primary detector: ``neurokit`` (gradient-based QRS detector of NeuroKit2, Makowski et al. 2021).
* Secondary detector: ``pantompkins1985`` (Pan and Tompkins 1985, as implemented in NeuroKit2). It is used only for
  the beat-agreement quality index bSQI (Li, Mark and Clifford 2008). On a seeded sample of 400 training-fold records
  it disagreed with the primary detector (bSQI < 0.8) in 8 % of leads, against 26 % for ``hamilton2002``, so it is the
  better reference for separating genuine noise from detector behaviour at 100 Hz.

Both detectors run on the 0.5-40 Hz band-passed signal. ``ecg_clean`` is avoided because its default power-line
stage is a moving average one 50 Hz period wide; at 100 Hz that becomes a two-sample forward-backward average
(-6 dB at 25 Hz), i.e. unrequested low-pass smoothing of the QRS band.

Polarity (feature extraction 1.2.0, TDR-032). The ``neurokit`` detector keeps only local *maxima* inside each
gradient-defined QRS segment (``scipy.signal.find_peaks``), so it misses beats in leads whose dominant QRS deflection
is negative (QS or rS complexes, inverted limb leads). Visual inspection of ECG 16497 showed 2 detected beats in
lead III against 17 in lead I. ``qrs_polarity`` therefore applies the rule of NeuroKit2's ``ecg_invert`` (median,
over every 2-s window, of the signed sample with the largest squared deviation from the mean) to the band-passed
lead, and the detector receives the lead multiplied by that sign. The rule uses amplitude only, never the detector
outputs, so it cannot bias the beat-agreement index. ``pantompkins1985`` squares the derivative and is unaffected.
Detected positions are refined on the original (non-inverted) lead to the largest absolute deflection within
+/-50 ms, so that negative-QRS leads (e.g. aVR) align with positive ones.

Multi-lead consensus (Pathway A) keeps a beat when at least half of the usable leads detect a peak within +/-50 ms.
"""

from __future__ import annotations

import math
import warnings

import neurokit2 as nk
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

POLARITY_MODES = ("as_is", "dominant_deflection")


class RPeakDetectionError(RuntimeError):
    pass


def detect_rpeaks(lead: np.ndarray, fs: float, method: str = "neurokit") -> np.ndarray:
    """Return sorted, unique R-peak sample indices for one filtered lead (empty array if none are found)."""
    array = np.asarray(lead, dtype=np.float64)
    if array.ndim != 1:
        raise ValueError("detect_rpeaks expects a 1-D signal")
    if not np.isfinite(array).all():
        raise RPeakDetectionError("signal contains non-finite samples")
    if np.ptp(array) == 0:
        return np.array([], dtype=int)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            info = nk.ecg_findpeaks(array, sampling_rate=int(fs), method=method, show=False)
        except (ValueError, IndexError, ZeroDivisionError) as exc:
            raise RPeakDetectionError(f"{method} failed: {exc}") from exc
    peaks = np.asarray(info.get("ECG_R_Peaks", []), dtype=float)
    peaks = peaks[np.isfinite(peaks)].astype(int)
    peaks = peaks[(peaks >= 0) & (peaks < array.size)]
    return np.unique(peaks)


def qrs_polarity(lead: np.ndarray, fs: float, window_s: float = 2.0) -> int:
    """Return -1 when the dominant deflection of a filtered lead is negative, otherwise +1.

    Rule of NeuroKit2 ``ecg_invert``: subtract the mean, take the signed value of the sample with the largest squared
    amplitude in every ``window_s`` window (stride one sample) and test the sign of their median.
    """
    array = np.asarray(lead, dtype=np.float64)
    if array.ndim != 1:
        raise ValueError("qrs_polarity expects a 1-D signal")
    if not np.isfinite(array).all():
        raise RPeakDetectionError("signal contains non-finite samples")
    if array.size == 0 or np.ptp(array) == 0:
        return 1
    window = min(array.size, max(1, int(round(window_s * fs))))
    rolled = sliding_window_view(array - array.mean(), window)
    extremes = np.take_along_axis(rolled, np.square(rolled).argmax(axis=1)[:, None], axis=1)
    return -1 if np.median(extremes) < 0 else 1


def detection_sign(lead: np.ndarray, fs: float, polarity: str = "dominant_deflection", window_s: float = 2.0) -> int:
    """Sign by which a lead is multiplied before detection (``as_is`` always returns +1)."""
    if polarity == "as_is":
        return 1
    if polarity == "dominant_deflection":
        return qrs_polarity(lead, fs, window_s)
    raise ValueError(f"unknown polarity mode {polarity!r}; expected one of {POLARITY_MODES}")


def refine_peaks(lead: np.ndarray, peaks: np.ndarray, fs: float, window_s: float = 0.05) -> np.ndarray:
    """Move each detection to the sample of largest absolute amplitude within +/- ``window_s``."""
    if peaks.size == 0:
        return peaks.astype(int)
    half = max(1, int(round(window_s * fs)))
    centred = np.asarray(lead) - np.median(lead)
    refined = []
    for peak in peaks:
        start, stop = max(0, peak - half), min(centred.size, peak + half + 1)
        refined.append(start + int(np.argmax(np.abs(centred[start:stop]))))
    return np.unique(np.asarray(refined, dtype=int))


def match_beats(first: np.ndarray, second: np.ndarray, tolerance_samples: int) -> int:
    """Number of one-to-one matches between two sorted peak lists within ``tolerance_samples``."""
    i = j = matched = 0
    while i < first.size and j < second.size:
        difference = int(first[i]) - int(second[j])
        if abs(difference) <= tolerance_samples:
            matched += 1
            i += 1
            j += 1
        elif difference < 0:
            i += 1
        else:
            j += 1
    return matched


def beat_agreement(first: np.ndarray, second: np.ndarray, fs: float, tolerance_s: float = 0.15) -> float:
    """bSQI = matched / (n1 + n2 - matched) (Li, Mark and Clifford 2008). ``NaN`` if neither detector fires."""
    if first.size == 0 and second.size == 0:
        return math.nan
    matched = match_beats(np.sort(first), np.sort(second), int(round(tolerance_s * fs)))
    return matched / (first.size + second.size - matched)


def consensus_peaks(
    peaks_by_lead: dict[str, np.ndarray], fs: float, tolerance_s: float = 0.05, min_fraction: float = 0.5
) -> np.ndarray:
    """Cluster per-lead detections and keep clusters supported by at least ``min_fraction`` of the leads given."""
    n_leads = len(peaks_by_lead)
    if n_leads == 0:
        return np.array([], dtype=int)
    min_support = max(1, math.ceil(min_fraction * n_leads))
    tolerance = int(round(tolerance_s * fs))
    events = sorted((int(index), lead) for lead, peaks in peaks_by_lead.items() for index in peaks)
    clusters: list[list[tuple[int, str]]] = []
    for index, lead in events:
        if clusters and index - clusters[-1][0][0] <= tolerance and lead not in {e[1] for e in clusters[-1]}:
            clusters[-1].append((index, lead))
        else:
            clusters.append([(index, lead)])
    beats = [int(round(np.median([e[0] for e in cluster]))) for cluster in clusters if len(cluster) >= min_support]
    beats = np.unique(np.asarray(beats, dtype=int))
    if beats.size > 1:
        # Two clusters closer than the tolerance belong to one QRS complex split by the greedy pass: merge them.
        keep = np.concatenate([[True], np.diff(beats) > tolerance])
        beats = beats[keep]
    return beats
