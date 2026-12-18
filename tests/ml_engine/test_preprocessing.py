"""ECG filtering, streaming filter, signal-quality assessment and R-peak processing (synthetic test fixtures)."""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from ml_engine.config import FilterConfig, QualityConfig
from ml_engine.preprocessing.filters import (
    CausalStreamingFilter,
    FilterConfigError,
    apply_filter,
    effective_cutoffs,
    validate_filter_config,
)
from ml_engine.preprocessing.quality import (
    LeadQuality,
    assess_lead,
    flat_run_seconds,
    longest_run,
    record_class_multilead,
)
from ml_engine.preprocessing.rpeaks import (
    RPeakDetectionError,
    beat_agreement,
    consensus_peaks,
    detect_rpeaks,
    detection_sign,
    qrs_polarity,
    refine_peaks,
)

FS = 100.0
FILTER = FilterConfig()
QUALITY = QualityConfig()


def _st_deviation(filtered: np.ndarray, beats_s: np.ndarray) -> float:
    """Mean ST level (80-120 ms after R) minus the PR baseline (100-70 ms before R) of the synthetic fixture."""
    deviations = []
    for beat in beats_s[1:-1]:
        r = int(round(beat * FS))
        deviations.append(filtered[r + 8 : r + 13].mean() - filtered[r - 10 : r - 6].mean())
    return float(np.mean(deviations))


def _assess(raw: np.ndarray) -> LeadQuality:
    filtered = apply_filter(raw, FILTER)
    finite = np.nan_to_num(filtered)
    oriented = finite * qrs_polarity(finite, FS)
    primary = detect_rpeaks(oriented, FS, "neurokit")
    secondary = detect_rpeaks(oriented, FS, "pantompkins1985")
    return assess_lead("II", raw, filtered, FS, primary, secondary, QUALITY)


# --------------------------------------------------------------------------- filter configuration
@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"fs_hz": 0.0}, "sampling frequency"),
        ({"fs_hz": -100.0}, "sampling frequency"),
        ({"fs_hz": math.nan}, "sampling frequency"),
        ({"lowpass_hz": 50.0}, "must lie in"),  # equal to the Nyquist frequency of 100 Hz data
        ({"lowpass_hz": 60.0}, "must lie in"),
        ({"highpass_hz": 0.0}, "must lie in"),
        ({"highpass_hz": 45.0}, "below the low-pass"),
        ({"lowpass_order": 0}, "order"),
        ({"highpass_order": 2.5}, "order"),
        ({"highpass_hz": None, "lowpass_hz": None}, "at least one"),
    ],
)
def test_invalid_filter_configurations_are_rejected(changes, message):
    with pytest.raises(FilterConfigError, match=message):
        validate_filter_config(dataclasses.replace(FILTER, **changes))


def test_default_filter_respects_nyquist_and_has_no_notch():
    validate_filter_config(FILTER)
    assert FILTER.lowpass_hz < FILTER.fs_hz / 2
    cutoffs = effective_cutoffs(FILTER)
    # Forward-backward filtering squares the magnitude response, so the -3 dB band narrows slightly.
    assert 0.5 < cutoffs["zero_phase_db_lower_3db_hz"] < 1.0
    assert 35.0 < cutoffs["zero_phase_db_upper_3db_hz"] < 40.0 < FILTER.fs_hz / 2
    assert not any("notch" in field.name for field in dataclasses.fields(FILTER))


# --------------------------------------------------------------------------- offline filtering
def test_apply_filter_preserves_input_and_restores_invalid_samples(synthetic_ecg):
    raw, _ = synthetic_ecg()
    raw[200:210] = np.nan  # 1 % missing: interpolated for filtering, NaN again in the output
    original = raw.copy()
    filtered = apply_filter(raw, FILTER)
    np.testing.assert_array_equal(raw, original)  # input not modified
    assert np.isnan(filtered[200:210]).all() and np.isfinite(np.delete(filtered, range(200, 210))).all()


def test_lead_with_too_many_missing_samples_becomes_all_nan(synthetic_twelve_lead):
    data = synthetic_twelve_lead()
    data[:100, 4] = np.nan  # 10 % missing in lead aVL
    filtered = apply_filter(data, FILTER)
    assert np.isnan(filtered[:, 4]).all()
    assert np.isfinite(np.delete(filtered, 4, axis=1)).all()


def test_apply_filter_rejects_short_or_badly_shaped_signals():
    with pytest.raises(ValueError, match="too short"):
        apply_filter(np.zeros(20), FILTER)
    with pytest.raises(ValueError, match="1-D or 2-D"):
        apply_filter(np.zeros((10, 10, 10)), FILTER)


def test_zero_phase_filter_does_not_shift_a_symmetric_pulse_but_causal_filter_does():
    t = np.arange(1000) / FS
    pulse = np.exp(-0.5 * ((t - 5.0) / 0.04) ** 2)
    zero_phase = apply_filter(pulse, FILTER)
    causal = apply_filter(pulse, FILTER, zero_phase=False)
    np.testing.assert_allclose(zero_phase[470:500], zero_phase[501:531][::-1], atol=1e-9)
    assert int(np.argmax(zero_phase)) == 500
    window = np.arange(450, 551)
    centroid = float(np.sum(window * causal[window] ** 2) / np.sum(causal[window] ** 2))
    assert centroid - 500 > 1.0  # causal filtering delays and smears the waveform


def test_zero_phase_filter_preserves_st_deviation_and_causal_filter_distorts_it(synthetic_ecg):
    """Evidence for TDR-029: the offline pipeline is zero-phase; causal 0.5 Hz high-pass alters ST levels."""
    elevated, beats = synthetic_ecg(st_shift_mv=0.2)
    normal, _ = synthetic_ecg()
    assert _st_deviation(apply_filter(elevated, FILTER), beats) == pytest.approx(0.2, abs=0.01)
    assert abs(_st_deviation(apply_filter(normal, FILTER), beats)) < 0.01
    assert abs(_st_deviation(apply_filter(normal, FILTER, zero_phase=False), beats)) > 0.03


# --------------------------------------------------------------------------- streaming filter
def test_streaming_filter_matches_one_shot_causal_filter_for_any_block_size(synthetic_twelve_lead):
    data = synthetic_twelve_lead(noise_mv=0.02)
    expected = apply_filter(data, FILTER, zero_phase=False)
    stream = CausalStreamingFilter(FILTER, n_channels=12)
    blocks = [data[:1], data[1:8], data[8:8], data[8:500], data[500:]]
    output = np.concatenate([stream.process(block) for block in blocks])
    np.testing.assert_allclose(output, expected, atol=1e-10)
    stream.reset()
    np.testing.assert_allclose(stream.process(data), expected, atol=1e-10)


def test_streaming_filter_rejects_invalid_input():
    stream = CausalStreamingFilter(FILTER, n_channels=1)
    with pytest.raises(ValueError, match="non-finite"):
        stream.process(np.array([0.1, np.nan, 0.2]))
    with pytest.raises(ValueError, match="expected shape"):
        stream.process(np.zeros((5, 2)))
    with pytest.raises(ValueError):
        CausalStreamingFilter(FILTER, n_channels=0)


# --------------------------------------------------------------------------- signal quality
def test_clean_noisy_inverted_and_st_shifted_leads_are_not_rejected_as_noise(synthetic_ecg):
    """Unusual but genuine morphology (inverted QRS, ST shift) must not be classed as poor quality."""
    for raw in (
        synthetic_ecg()[0],
        -synthetic_ecg()[0],
        synthetic_ecg(st_shift_mv=0.2)[0],
        synthetic_ecg(noise_mv=0.05, seed=3)[0],
    ):
        quality = _assess(raw)
        assert quality.failures == [] and quality.flags == [] and quality.quality_class == "good"


def test_flat_lead_is_a_hard_failure():
    quality = _assess(np.full(1000, 0.25))
    assert "flat_lead" in quality.failures and "negligible_amplitude" in quality.failures
    assert quality.quality_class == "unusable" and not quality.usable


def test_mostly_missing_lead_is_unusable(synthetic_ecg):
    raw, _ = synthetic_ecg()
    raw[::10] = np.nan  # 10 % invalid samples
    quality = assess_lead("II", raw, apply_filter(raw, FILTER), FS, np.array([]), np.array([]), QUALITY)
    assert quality.failures == ["missing_samples"] and quality.quality_class == "unusable"


def test_saturated_lead_is_a_hard_failure(synthetic_ecg):
    raw, _ = synthetic_ecg()
    raw[100:130] = 32.767  # 3 % of samples at the 16-bit limit
    assert "saturation" in _assess(raw).failures


def test_short_flat_segment_and_few_beats_are_soft_flags(synthetic_ecg):
    raw, _ = synthetic_ecg()
    raw[300:450] = raw[300]  # 1.5 s flat segment: suspicious, not disqualifying
    quality = _assess(raw)
    assert quality.failures == [] and "flatline_segment" in quality.flags
    filtered = apply_filter(raw, FILTER)
    few = assess_lead("II", raw, filtered, FS, np.array([150, 250]), np.array([150, 250]), QUALITY)
    assert {"insufficient_beats", "flatline_segment"} <= set(few.flags) and few.quality_class == "poor"


def test_quality_class_mapping_and_record_class():
    assert LeadQuality("II", {}).quality_class == "good"
    assert LeadQuality("II", {}, flags=["clipping"]).quality_class == "acceptable"
    assert LeadQuality("II", {}, flags=["clipping", "implausible_rr"]).quality_class == "poor"
    assert LeadQuality("II", {}, failures=["flat_lead"]).quality_class == "unusable"
    good, poor, unusable = LeadQuality("x", {}), LeadQuality("x", {}, flags=["a", "b"]), LeadQuality("x", {}, ["f"])
    assert record_class_multilead([good] * 12, QUALITY) == "good"
    assert record_class_multilead([good] * 8 + [poor] * 4, QUALITY) == "poor"
    assert record_class_multilead([good] * 8 + [unusable] * 4, QUALITY) == "unusable"


def test_run_length_helpers():
    assert longest_run(np.array([0, 1, 1, 0, 1, 1, 1, 0], dtype=bool)) == 3
    assert longest_run(np.zeros(5, dtype=bool)) == 0
    assert flat_run_seconds(np.r_[np.zeros(250), np.arange(750.0)], FS, 0.001) == pytest.approx(2.5, abs=0.02)


# --------------------------------------------------------------------------- R-peaks
def test_rpeak_detectors_find_every_synthetic_beat(synthetic_ecg):
    raw, beats = synthetic_ecg(hr_bpm=75, noise_mv=0.02, seed=1)
    filtered = apply_filter(raw, FILTER)
    expected = np.round(beats * FS).astype(int)
    # Primary detector (used for consensus beats and all features): within one sample after refinement.
    primary = refine_peaks(filtered, detect_rpeaks(filtered, FS, "neurokit"), FS)
    assert primary.size == expected.size and np.max(np.abs(primary - expected)) <= 1
    # Secondary detector marks beats on its integrated signal (a few samples from the apex); it is used only for
    # the bSQI agreement index, whose matching tolerance is 150 ms.
    secondary = detect_rpeaks(filtered, FS, "pantompkins1985")
    assert secondary.size == expected.size
    assert np.max(np.abs(secondary - expected)) <= QUALITY.beat_match_tolerance_s * FS
    assert beat_agreement(primary, secondary, FS, QUALITY.beat_match_tolerance_s) == 1.0


def test_rpeak_detection_input_handling():
    with pytest.raises(RPeakDetectionError):
        detect_rpeaks(np.r_[np.zeros(500), np.nan, np.zeros(499)], FS)
    with pytest.raises(ValueError):
        detect_rpeaks(np.zeros((10, 2)), FS)
    assert detect_rpeaks(np.full(1000, 0.3), FS).size == 0


def test_polarity_follows_the_dominant_deflection(synthetic_ecg):
    filtered = apply_filter(synthetic_ecg()[0], FILTER)
    assert qrs_polarity(filtered, FS) == 1 and qrs_polarity(-filtered, FS) == -1
    assert detection_sign(-filtered, FS, "as_is") == 1
    assert detection_sign(-filtered, FS, "dominant_deflection") == -1
    with pytest.raises(ValueError, match="unknown polarity"):
        detection_sign(filtered, FS, "absolute")


def test_beat_agreement_and_consensus():
    peaks = np.array([100, 200, 300, 400])
    assert beat_agreement(peaks, peaks, FS) == 1.0
    assert beat_agreement(peaks, np.array([102, 300]), FS) == 0.5
    assert math.isnan(beat_agreement(np.array([]), np.array([]), FS))
    by_lead = {"I": peaks, "II": peaks + 2, "III": peaks - 1, "V1": np.array([100, 250, 300, 400])}
    np.testing.assert_array_equal(consensus_peaks(by_lead, FS), [100, 200, 300, 400])
    assert consensus_peaks({}, FS).size == 0
