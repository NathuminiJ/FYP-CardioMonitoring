"""Multimodal context interfaces and the guards that prevent fabricated pairing of independent data (TDR-041).

SYNTHETIC TEST FIXTURES: the vitals message is the documented example from api-data-contracts.md (section 8); subject
references are random UUIDs and model hashes are dummy strings. No values represent a real patient or a real model.
"""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from ml_engine.features.registry import PATHWAY_A, PATHWAY_B
from ml_engine.multimodal import (
    ActivityContext,
    ContextWindow,
    EcgClassificationOutput,
    HeartRate,
    ProvenanceError,
    QualityAssessment,
    SpO2,
    assert_supervised_multimodal_training_allowed,
    ensure_same_acquisition,
    merge_modalities,
)
from ml_engine.multimodal.interfaces import PATHWAY_MULTILEAD, PATHWAY_SINGLE_LEAD
from ml_engine.multimodal.pairing import STUDY_PROTOCOL_KEY

SUBJECT = str(uuid.UUID(int=0x5EED_CAFE_F00D))  # contains hex letters, so the upper-case variant differs
START = datetime(2026, 12, 18, 9, 0, 0, tzinfo=UTC)
CONTRACT_EXAMPLE = {
    "schema": "cardiomon.vitals.v1",
    "device_id": "cm-esp32-a1b2c3",
    "boot_id": 3735928559,
    "seq": 512,
    "window_start_ms": 1797528050000,
    "window_s": 5,
    "time_source": "sntp",
    "uptime_ms": 912345,
    "heart_rate": {"value": 74.0, "unit": "bpm", "method": "ecg_r_peak",
                   "quality": {"sqi": 0.90, "class": "good", "flags": []}, "missing_reason": None},
    "pulse_rate": {"value": 75.0, "unit": "bpm", "method": "ppg_max30102",
                   "quality": {"sqi": 0.80, "class": "good", "flags": []}, "missing_reason": None},
    "spo2": {"value": None, "unit": "percent", "method": "ppg_max30102", "quality": None,
             "missing_reason": "warming_up"},
    "skin_temperature": {"value": 33.42, "unit": "degC", "method": "ds18b20", "quality": None, "missing_reason": None},
    "activity": {"class": "rest", "movement_index": {"value": 12.3, "unit": "milli_g"}, "posture": "upright",
                 "method": "mpu6050_enmo_v1", "missing_reason": None},
    "data_origin": "physical_sensor",
    "delivery_mode": "live",
    "firmware_version": "0.1.0",
}  # fmt: skip


def classification(**overrides) -> EcgClassificationOutput:
    values = {
        "status": "completed",
        "pathway": PATHWAY_SINGLE_LEAD,
        "model_id": "mi_single_lead_xgb",
        "model_version": "0.1.0",
        "artifact_sha256": "ab" * 32,
        "experimental_score": 0.7,
        "decision_threshold": 0.5,
        "predicted_label": "abnormal_pattern_suspected",
    }
    return EcgClassificationOutput(**{**values, **overrides})


def heart_rate(value: float = 72.0) -> HeartRate:
    return HeartRate(value=value, method="ecg_r_peak")


def ptbxl_window(**overrides) -> ContextWindow:
    values = {
        "subject_ref": "ptbxl-ecg-12140",
        "data_origin": "public_dataset",
        "delivery_mode": "replay",
        "source_ref": {"dataset": "PTB-XL", "version": "1.0.3", "ecg_id": 12140},
        "window_start": START,
        "window_s": 10.0,
        "heart_rate": heart_rate(),
    }
    return ContextWindow(**{**values, **overrides})


def sensor_window(**overrides) -> ContextWindow:
    values = {
        "subject_ref": SUBJECT,
        "device_id": "cm-esp32-a1b2c3",
        "data_origin": "physical_sensor",
        "delivery_mode": "live",
        "window_start": START,
        "window_s": 5.0,
        "spo2": SpO2(value=97.0, method="ppg_max30102"),
    }
    return ContextWindow(**{**values, **overrides})


# --------------------------------------------------------------------------- device message parsing
def test_contract_example_message_parses_with_missing_values_kept_explicit():
    window = ContextWindow.from_vitals_payload(CONTRACT_EXAMPLE, subject_ref=SUBJECT)
    assert window.window_start == datetime.fromtimestamp(1797528050, tz=UTC) and window.timestamp_quality == "device"
    assert window.heart_rate.value == 74.0 and window.heart_rate.quality.usable
    assert window.spo2.value is None and window.activity.movement_index_milli_g == 12.3
    assert window.available_modalities() == ("heart_rate", "pulse_rate", "skin_temperature", "activity")
    assert window.missing_modalities() == {
        "ecg_classification": "not_measured",
        "ecg_quality": "not_measured",
        "spo2": "warming_up",
    }
    summary = window.context_summary()
    assert summary["spo2_percent"] is None and summary["clinically_validated"] is False
    assert summary["window_start"].endswith("Z") and summary["activity_class"] == "rest"


def test_unsynced_device_time_requires_the_receive_time():
    payload = {**CONTRACT_EXAMPLE, "time_source": "unsynced"}
    with pytest.raises(ValueError, match="received_at"):
        ContextWindow.from_vitals_payload(payload, subject_ref=SUBJECT)
    received = datetime(2026, 12, 18, 14, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    window = ContextWindow.from_vitals_payload(payload, subject_ref=SUBJECT, received_at=received)
    assert window.timestamp_quality == "estimated" and window.window_start == datetime(2026, 12, 18, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("schema",), "cardiomon.vitals.v0", "expected schema"),
        (("heart_rate", "unit"), "Hz", "unit must be 'bpm'"),
        (("activity", "movement_index", "unit"), "g", "milli_g"),
        (("device_id",), "cm-sim-a1b2c3", "physical_sensor data requires"),
        (("delivery_mode",), "streaming", "delivery_mode"),
    ],
)
def test_malformed_device_messages_are_rejected(path, value, message):
    payload = copy.deepcopy(CONTRACT_EXAMPLE)
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError, match=message):
        ContextWindow.from_vitals_payload(payload, subject_ref=SUBJECT)


# --------------------------------------------------------------------------- measurements
def test_measurements_carry_a_value_or_a_reason_never_both_or_neither():
    with pytest.raises(ValidationError, match="exactly one"):
        HeartRate(value=70.0, method="ecg_r_peak", missing_reason="lead_off")
    with pytest.raises(ValidationError, match="exactly one"):
        HeartRate(value=None, method="ecg_r_peak")
    with pytest.raises(ValidationError, match="plausibility"):
        HeartRate(value=300.0, method="ecg_r_peak")
    with pytest.raises(ValidationError, match="method"):
        HeartRate(value=70.0, method="ppg_max30102")  # pulse rate is a different measurement
    with pytest.raises(ValidationError, match="unit"):
        SpO2(value=0.97, unit="fraction", method="ppg_max30102")


@pytest.mark.parametrize(
    ("raw", "reason"), [(300.0, "out_of_range"), (float("nan"), "out_of_range"), (None, "not_measured")]
)
def test_raw_device_values_that_are_not_plausible_become_missing(raw, reason):
    measurement = HeartRate.from_raw(raw, "ecg_r_peak")
    assert measurement.value is None and measurement.missing_reason == reason and not measurement.available
    with pytest.raises(ValueError, match="both supplied"):
        HeartRate.from_raw(70.0, "ecg_r_peak", missing_reason="lead_off")


def test_activity_and_quality_objects():
    with pytest.raises(ValidationError, match="unknown"):
        ActivityContext(activity_class="rest", missing_reason="sensor_error")
    assert not ActivityContext(activity_class="unknown", missing_reason="sensor_error").available
    assert not QualityAssessment(quality_class="poor").usable
    with pytest.raises(ValidationError):
        QualityAssessment(quality_class="good", sqi=1.5)


# --------------------------------------------------------------------------- experimental ECG classification output
def test_classification_output_is_experimental_and_internally_consistent():
    output = classification()
    assert output.clinically_validated is False and "not" in output.disclaimer.lower()
    assert classification(predicted_label="indeterminate").predicted_label == "indeterminate"
    assert classification(status="rejected_low_quality", experimental_score=None, predicted_label=None).status


@pytest.mark.parametrize(
    "overrides",
    [
        {"predicted_label": "no_abnormal_pattern_detected"},  # contradicts score 0.7 >= threshold 0.5
        {"decision_threshold": None},
        {"status": "insufficient_data"},  # a score without a completed inference
        {"status": "error", "experimental_score": None},  # carries a positive label
        {"clinically_validated": True},
        {"model_id": "MI-Model"},
        {"model_version": "v1"},
        {"artifact_sha256": "abc"},
        {"experimental_score": 1.2},
    ],
)
def test_inconsistent_classification_outputs_are_rejected(overrides):
    with pytest.raises(ValidationError):
        classification(**overrides)


# --------------------------------------------------------------------------- provenance of context windows
def test_public_dataset_windows_carry_only_what_the_dataset_recorded():
    window = ptbxl_window(ecg_classification=classification(), ecg_quality=QualityAssessment(quality_class="good"))
    assert window.available_modalities() == ("heart_rate", "ecg_quality", "ecg_classification")
    assert ptbxl_window(ecg_classification=classification(pathway=PATHWAY_MULTILEAD)).ecg_classification
    with pytest.raises(ValidationError, match="paired observations"):
        ptbxl_window(spo2=SpO2(value=97.0, method="ppg_max30102"))  # an SpO2 value PTB-XL never recorded


@pytest.mark.parametrize(
    ("factory", "overrides", "message"),
    [
        (ptbxl_window, {"delivery_mode": "live"}, "replayed"),
        (ptbxl_window, {"source_ref": None}, "source_ref is required"),
        (ptbxl_window, {"device_id": "cm-esp32-a1b2c3"}, "physical device"),
        (sensor_window, {"device_id": "cm-sim-a1b2c3"}, "requires a cm-esp32"),
        (sensor_window, {"data_origin": "simulated", "source_ref": {"generator": "sim"}}, "physical device"),
        (sensor_window, {"data_origin": "manual_entry", "device_id": None, "delivery_mode": "backfill"}, "backfill"),
        (sensor_window, {"subject_ref": "patient-17"}, "UUID"),
        (sensor_window, {"subject_ref": SUBJECT.upper()}, "lowercase"),
        (sensor_window, {"ecg_classification": classification(pathway=PATHWAY_MULTILEAD)}, "pathway A"),
        (sensor_window, {"spo2": SpO2(value=None, method="ppg_max30102", missing_reason="no_contact")}, "at least one"),
        (sensor_window, {"window_start": datetime(2026, 12, 18, 9, 0)}, "timezone"),
        (sensor_window, {"window_s": 0.0}, "greater than 0"),
    ],
)
def test_windows_with_inconsistent_provenance_are_rejected(factory, overrides, message):
    with pytest.raises(ValidationError, match=message):
        factory(**overrides)


def test_window_times_are_normalised_to_utc():
    local = datetime(2026, 12, 18, 14, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert sensor_window(window_start=local).window_start == START


# --------------------------------------------------------------------------- pairing guards
def test_only_windows_of_one_acquisition_are_analysed_together():
    first, second = sensor_window(), sensor_window(window_start=START + timedelta(seconds=5))
    ensure_same_acquisition([first, second])
    with pytest.raises(ProvenanceError, match="subject_ref"):
        ensure_same_acquisition([first, sensor_window(subject_ref=str(uuid.UUID(int=99)), window_start=START)])
    with pytest.raises(ProvenanceError, match="source_ref"):
        ensure_same_acquisition([ptbxl_window(), ptbxl_window(source_ref={"dataset": "PTB-XL", "ecg_id": 5024})])
    with pytest.raises(ProvenanceError, match="duplicate"):
        ensure_same_acquisition([first, first])
    with pytest.raises(ValueError, match="no context windows"):
        ensure_same_acquisition([])


def test_modalities_of_one_window_merge_but_independent_sources_do_not():
    vitals = sensor_window()
    ecg = sensor_window(spo2=None, heart_rate=heart_rate(), window_start=START + timedelta(milliseconds=400))
    merged = merge_modalities(vitals, ecg)
    assert merged.available_modalities() == ("heart_rate", "spo2") and merged.window_start == START
    with pytest.raises(ProvenanceError, match="same time"):
        merge_modalities(
            vitals, sensor_window(spo2=None, heart_rate=heart_rate(), window_start=START + timedelta(seconds=3))
        )
    with pytest.raises(ProvenanceError, match="different acquisitions"):
        merge_modalities(ptbxl_window(), sensor_window())  # a PTB-XL ECG and a wearable SpO2 are not paired
    with pytest.raises(ProvenanceError, match="refusing to choose"):
        merge_modalities(vitals, sensor_window(window_start=START + timedelta(milliseconds=200)))


def test_supervised_multimodal_training_needs_paired_protocol_data():
    protocol = {STUDY_PROTOCOL_KEY: "approved-protocol-ref"}
    with pytest.raises(ProvenanceError, match="not paired patient observations"):
        assert_supervised_multimodal_training_allowed([ptbxl_window()])
    with pytest.raises(ProvenanceError, match="not paired patient observations"):
        assert_supervised_multimodal_training_allowed(
            [sensor_window(data_origin="simulated", device_id="cm-sim-a1b2c3", source_ref={"generator": "sim"})]
        )
    with pytest.raises(ProvenanceError, match="approved paired-data protocol"):
        assert_supervised_multimodal_training_allowed([sensor_window()])
    with pytest.raises(ProvenanceError, match="ECG-only"):
        assert_supervised_multimodal_training_allowed(
            [sensor_window(spo2=None, heart_rate=heart_rate(), source_ref=protocol)]
        )
    with pytest.raises(ValueError, match="no context windows"):
        assert_supervised_multimodal_training_allowed([])
    assert_supervised_multimodal_training_allowed([sensor_window(source_ref=protocol)])  # the only accepted case


def test_pathway_identifiers_match_the_feature_registry():
    assert (PATHWAY_MULTILEAD, PATHWAY_SINGLE_LEAD) == (PATHWAY_A, PATHWAY_B)
