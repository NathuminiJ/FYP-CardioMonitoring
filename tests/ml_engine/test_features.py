"""Feature extraction: rhythm, time-domain, spectral and morphology features, plus the feature registry."""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from ml_engine.config import PTBXL_LEADS, FeatureConfig, FilterConfig
from ml_engine.features.morphology import MORPH_GLOBAL_KEYS, MORPH_LEAD_KEYS, morphology_features
from ml_engine.features.registry import (
    FEATURE_EXTRACTION_VERSION,
    PATHWAY_A,
    PATHWAY_B,
    STAGES,
    feature_columns,
    feature_dictionary,
)
from ml_engine.features.rhythm import RHYTHM_KEYS, rhythm_features
from ml_engine.features.spectral import spectral_features, spectral_keys
from ml_engine.features.time_domain import TIME_DOMAIN_KEYS, time_domain_features
from ml_engine.pipeline.feature_qa import FORBIDDEN_NAME_TOKENS
from ml_engine.preprocessing.filters import apply_filter

FS = 100.0
FEATURES = FeatureConfig()


# --------------------------------------------------------------------------- rhythm (ultra-short records)
def test_rhythm_features_from_known_rr_intervals():
    peaks = np.cumsum([50, 70, 90, 70, 90, 70, 90])  # RR = 700/900 ms alternating
    result = rhythm_features(peaks, FS, FEATURES)
    assert set(result) == set(RHYTHM_KEYS)
    assert result["rpeak_count"] == 7
    assert result["hr_bpm"] == pytest.approx(75.0)
    assert result["rr_mean_ms"] == pytest.approx(800.0) and result["rr_median_ms"] == pytest.approx(800.0)
    assert result["sdnn_ms"] == pytest.approx(math.sqrt(6 * 100**2 / 5))
    assert result["rmssd_ms"] == pytest.approx(200.0)
    assert result["rr_cv"] == pytest.approx(result["sdnn_ms"] / 800.0)


def test_implausible_intervals_are_excluded_not_averaged():
    peaks = np.array([50, 130, 210, 290, 370, 450, 750, 830])  # one 3-s gap (missed beats)
    result = rhythm_features(peaks, FS, FEATURES)
    assert result["rr_max_ms"] == pytest.approx(800.0) and result["hr_bpm"] == pytest.approx(75.0)
    assert result["rmssd_ms"] == pytest.approx(0.0)  # differences across the gap are not used


def test_too_few_beats_give_missing_values_not_estimates():
    few = rhythm_features(np.array([100, 180, 260]), FS, FEATURES)  # two RR intervals
    assert few["rpeak_count"] == 3 and all(math.isnan(few[key]) for key in RHYTHM_KEYS if key != "rpeak_count")
    basic_only = rhythm_features(np.array([100, 180, 260, 340, 420]), FS, FEATURES)  # four RR intervals
    assert basic_only["hr_bpm"] == pytest.approx(75.0)
    assert math.isnan(basic_only["sdnn_ms"]) and math.isnan(basic_only["rmssd_ms"])
    assert math.isnan(rhythm_features(np.array([], dtype=int), FS, FEATURES)["hr_bpm"])


# --------------------------------------------------------------------------- time and frequency domain
def test_time_domain_features_of_a_known_sine():
    t = np.arange(1000) / FS
    sine = 0.5 * np.sin(2 * np.pi * 2.5 * t)  # 2.5 Hz at 100 Hz samples the peaks exactly (25 full cycles)
    result = time_domain_features(sine, FS)
    assert set(result) == set(TIME_DOMAIN_KEYS)
    assert result["mean_mv"] == pytest.approx(0.0, abs=1e-12)
    assert result["rms_mv"] == pytest.approx(0.5 / math.sqrt(2), rel=1e-3)
    assert result["ptp_mv"] == pytest.approx(1.0, rel=1e-3)
    assert result["energy_mv2s"] == pytest.approx(np.sum(sine**2) / FS)
    assert result["skewness"] == pytest.approx(0.0, abs=1e-9)


def test_time_domain_features_ignore_invalid_samples_and_handle_degenerate_input():
    values = np.r_[np.full(500, 1.0), np.full(500, np.nan)]
    constant = time_domain_features(values, FS)
    assert constant["mean_mv"] == 1.0 and constant["std_mv"] == 0.0 and math.isnan(constant["skewness"])
    assert all(math.isnan(value) for value in time_domain_features(np.array([np.nan, 1.0]), FS).values())


def test_spectral_features_locate_a_known_frequency_and_partition_power():
    t = np.arange(1000) / FS
    result = spectral_features(np.sin(2 * np.pi * 10.0 * t), FS, FEATURES)
    assert set(result) == set(spectral_keys(FEATURES))
    assert result["dom_freq_hz"] == pytest.approx(10.0)
    assert result["rbp_5_15"] > 0.95
    relative = [result[key] for key in result if key.startswith("rbp_")]
    assert sum(relative) == pytest.approx(1.0, abs=1e-9)
    assert 0.0 <= result["spec_entropy"] <= 1.0


def test_spectral_features_of_degenerate_signals_are_missing():
    assert all(math.isnan(value) for value in spectral_features(np.ones(10), FS, FEATURES).values())
    silent = spectral_features(np.zeros(1000), FS, FEATURES)
    assert silent["total_power_mv2"] == 0.0 and math.isnan(silent["dom_freq_hz"])


# --------------------------------------------------------------------------- morphology (template delineation)
def _morphology(st_shift_mv: float, synthetic_ecg, synthetic_twelve_lead, beats_used: slice = slice(None)):
    _, beats = synthetic_ecg(st_shift_mv=st_shift_mv)
    filtered = apply_filter(synthetic_twelve_lead(st_shift_mv=st_shift_mv), FilterConfig())
    peaks = np.round(beats * FS).astype(int)[beats_used]
    return morphology_features(filtered, PTBXL_LEADS, [True] * 12, peaks, 60 / 72, FS, FEATURES)


def test_morphology_recovers_known_synthetic_amplitudes_and_st_shift(synthetic_ecg, synthetic_twelve_lead):
    per_lead, global_features, info = _morphology(0.2, synthetic_ecg, synthetic_twelve_lead)
    assert info["status"] == "ok" and info["reliable_leads"] == 12
    lead_ii, lead_avr = per_lead["II"], per_lead["AVR"]
    assert lead_ii["st_j60_mv"] == pytest.approx(0.2, abs=0.02)
    assert lead_avr["st_j60_mv"] == pytest.approx(-0.85 * 0.2, abs=0.02)  # reciprocal change in aVR
    assert lead_ii["r_amp_mv"] == pytest.approx(1.0, abs=0.05)
    assert lead_ii["t_amp_mv"] == pytest.approx(0.3, abs=0.03)
    assert lead_ii["p_amp_mv"] == pytest.approx(0.15, abs=0.02)
    assert 40.0 <= global_features["qrs_dur_ms"] <= 200.0
    baseline_ii = _morphology(0.0, synthetic_ecg, synthetic_twelve_lead)[0]["II"]
    assert baseline_ii["st_j60_mv"] == pytest.approx(0.0, abs=0.02)


def test_morphology_reports_missing_values_when_no_template_can_be_formed(synthetic_ecg, synthetic_twelve_lead):
    per_lead, global_features, info = _morphology(0.0, synthetic_ecg, synthetic_twelve_lead, slice(0, 2))
    assert info["status"] == "too_few_complete_beats"
    assert all(math.isnan(value) for value in global_features.values())
    assert all(math.isnan(per_lead[lead][key]) for lead in PTBXL_LEADS for key in MORPH_LEAD_KEYS)
    assert set(global_features) == set(MORPH_GLOBAL_KEYS)


# --------------------------------------------------------------------------- registry and feature dictionary
def test_pathway_schemas_are_separate_and_have_the_documented_sizes():
    multilead, single = feature_columns(PATHWAY_A), feature_columns(PATHWAY_B)
    assert (len(multilead), len(single)) == (397, 45)
    assert len(set(multilead)) == len(multilead) and len(set(single)) == len(single)
    assert set(multilead).isdisjoint(single)
    assert all(name.startswith("sl__") for name in single)
    assert all(name.split("__")[0] in (*PTBXL_LEADS, "global", "rhythm") for name in multilead)
    assert feature_columns(PATHWAY_B, ("baseline",)) == single[:33]


def test_single_lead_schema_depends_only_on_the_configured_lead():
    dictionary = feature_dictionary()
    single = dictionary[dictionary["pathway"].eq(PATHWAY_B)]
    assert single["applicable_lead"].str.contains(FEATURES.single_lead).all()
    assert not single["applicable_lead"].str.contains("12-lead").any()


def test_feature_dictionary_is_complete_and_contains_no_identifiers_or_labels():
    dictionary = feature_dictionary()
    assert len(dictionary) == 442 and dictionary["feature_name"].is_unique
    required = ["unit", "description", "extraction_method", "missing_value_behaviour", "scientific_rationale",
                "known_limitations", "applicable_lead"]  # fmt: skip
    for column in required:
        assert dictionary[column].astype(str).str.strip().ne("").all(), column
    assert set(dictionary["extraction_stage"]) == set(STAGES)
    assert dictionary["feature_extraction_version"].eq(FEATURE_EXTRACTION_VERSION).all()
    names = dictionary["feature_name"].str.lower()
    assert not names.apply(lambda name: any(token in name for token in FORBIDDEN_NAME_TOKENS)).any()
    hrv = dictionary[dictionary["feature_name"].str.contains("sdnn|rmssd")]
    assert hrv["known_limitations"].str.contains("10-s|ultra-short|short", case=False).all()


def test_morphology_method_text_follows_the_configured_delineation_parameters():
    # the dictionary once stated a stale 15 % QRS slope threshold after calibration had selected 8 % (TDR-037)
    for fraction, expected in ((FEATURES.qrs_slope_fraction, "below 8 % of its maximum"), (0.12, "below 12 %")):
        config = dataclasses.replace(FEATURES, qrs_slope_fraction=fraction, min_beats_for_template=4)
        dictionary = feature_dictionary(config)
        morphology = dictionary[dictionary["extraction_stage"].eq("morphology")]
        assert morphology["extraction_method"].str.contains(expected, regex=False).all()
        assert morphology["missing_value_behaviour"].str.contains("fewer than 4 complete beats", regex=False).all()
        assert morphology["missing_value_behaviour"].str.contains("outside 40-200 ms", regex=False).all()
        baseline = dictionary[dictionary["extraction_stage"].eq("baseline")]
        assert not baseline["extraction_method"].str.contains("complete beats", regex=False).any()
