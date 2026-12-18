"""Record loading and the chunked, resumable extraction stage, run on synthetic WFDB records.

SYNTHETIC TEST FIXTURES: every record here is written by ``wfdb.wrsamp`` into a pytest temporary directory in the
PTB-XL file layout. The tests check loading, validation, failure reporting, resumability and reproducibility; they make
no claim about real ECG data.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from ml_engine.config import PTBXL_LEADS, DataPaths, ProcessingConfig
from ml_engine.features.extractor import TABLES_BY_STAGE, extract_record
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B, feature_columns
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.runner import CachePlanMismatch, load_stage_tables, plan_stage, run_stage, stage_cache_key
from ml_engine.ptbxl.records import RecordLoadError, load_record, record_integrity

CONFIG = ProcessingConfig()
HEART_RATES = (55, 64, 72, 88, 104)


@pytest.fixture
def records(tmp_layout, write_record, synthetic_twelve_lead) -> pd.DataFrame:
    raw = tmp_layout.paths.raw_dir
    rows = [
        {"ecg_id": ecg_id, "filename_lr": write_record(raw, ecg_id, synthetic_twelve_lead(hr_bpm=hr, noise_mv=0.01))}
        for ecg_id, hr in enumerate(HEART_RATES, start=1)
    ]
    rows.append({"ecg_id": 6, "filename_lr": "records100/00000/00006_lr"})  # listed in the metadata, file absent
    return pd.DataFrame(rows)


def _sorted(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.sort_values("ecg_id").reset_index(drop=True)


# --------------------------------------------------------------------------- record loading and validation
def test_record_loader_returns_millivolts_and_marks_invalid_samples(tmp_layout, write_record, synthetic_twelve_lead):
    raw = tmp_layout.paths.raw_dir
    signal = synthetic_twelve_lead()
    signal[100:105, 2] = np.nan  # written as the WFDB invalid-sample code
    record = load_record(raw, write_record(raw, 1, signal), 1)
    assert record.signal_mv.shape == (1000, 12) and record.fs_hz == 100.0 and record.duration_s == 10.0
    assert record.leads == PTBXL_LEADS and set(record.units) == {"mV"}
    assert record.n_invalid_samples == 5 and np.isnan(record.signal_mv[100:105, 2]).all()
    np.testing.assert_allclose(np.nan_to_num(record.signal_mv), np.nan_to_num(signal), atol=0.0006)  # 1 uV steps


@pytest.mark.parametrize("filename", ["/etc/passwd", "../outside/00001_lr", "records100/../../00001_lr"])
def test_unsafe_record_paths_are_rejected(tmp_layout, filename):
    with pytest.raises(RecordLoadError) as error:
        load_record(tmp_layout.paths.raw_dir, filename, 1)
    assert error.value.reason == "record_path_invalid"


def test_invalid_records_are_reported_with_a_reason(tmp_layout, write_record, synthetic_twelve_lead):
    raw = tmp_layout.paths.raw_dir
    cases = {
        "record_file_missing": "records100/00000/00009_lr",
        "sampling_frequency_mismatch": write_record(raw, 2, synthetic_twelve_lead(fs=250.0, duration_s=4.0), fs=250.0),
        "signal_shape_mismatch": write_record(raw, 3, synthetic_twelve_lead(duration_s=5.0)),
        "lead_order_mismatch": write_record(raw, 4, synthetic_twelve_lead(), leads=PTBXL_LEADS[::-1]),
        "units_mismatch": write_record(raw, 5, synthetic_twelve_lead(), unit="uV"),
    }
    corrupted = write_record(raw, 7, synthetic_twelve_lead())
    with (raw / f"{corrupted}.dat").open("r+b") as handle:  # flip one stored sample
        handle.seek(2000)
        handle.write(b"\x7f\x7f")
    cases["checksum_mismatch"] = corrupted
    for reason, filename in cases.items():
        result = record_integrity(raw, filename, 1)  # never raises
        assert result["integrity_ok"] is False and result["integrity_reason"] == reason, reason


# --------------------------------------------------------------------------- per-record extraction
def test_extract_record_returns_traceable_rows_or_failure_rows(tmp_layout, records):
    raw = tmp_layout.paths.raw_dir
    baseline = extract_record(raw, records.loc[0, "filename_lr"], 1, CONFIG, "baseline")
    assert set(baseline) == set(TABLES_BY_STAGE["baseline"]) and baseline["failures"] == []
    row_a, row_b = baseline["features_A"][0], baseline["features_B"][0]
    assert row_a["ecg_id"] == row_b["ecg_id"] == baseline["quality"][0]["ecg_id"] == 1
    assert set(feature_columns(PATHWAY_A, ("baseline",))) <= set(row_a)
    assert set(feature_columns(PATHWAY_B, ("baseline",))) <= set(row_b)
    assert not any(column.startswith("sl__") for column in row_a)
    assert row_b["sl__hr_bpm"] == pytest.approx(HEART_RATES[0], abs=1.0)
    morphology = extract_record(raw, records.loc[0, "filename_lr"], 1, CONFIG, "morphology")
    assert morphology["morph_info"][0]["ecg_id"] == 1 and morphology["failures"] == []
    missing = extract_record(raw, "records100/00000/00006_lr", 6, CONFIG, "baseline")
    assert missing["features_A"] == [] and missing["quality"] == []
    assert missing["failures"] == [
        {"ecg_id": 6, "stage": "baseline", "reason": "record_file_missing", "detail": missing["failures"][0]["detail"]}
    ]
    with pytest.raises(ValueError, match="unknown stage"):
        extract_record(raw, records.loc[0, "filename_lr"], 1, CONFIG, "everything")


# --------------------------------------------------------------------------- resumable chunked processing
def test_extraction_resumes_only_unfinished_chunks_with_identical_results(tmp_layout, records):
    plan = plan_stage(tmp_layout, CONFIG, "baseline", records, chunk_size=2)
    assert len(plan.chunks) == 3
    first = run_stage(tmp_layout, CONFIG, plan, workers=1)
    assert first["complete"] and first["this_run"]["chunks_processed"] == 3
    tables = load_stage_tables(plan)
    assert sorted(tables["features_A"]["ecg_id"]) == [1, 2, 3, 4, 5]
    assert tables["failures"]["ecg_id"].tolist() == [6]  # failure recorded, not silently dropped

    plan.done_marker(1).unlink()  # simulate an interruption that lost the second chunk
    with pytest.raises(RuntimeError, match="incomplete"):
        load_stage_tables(plan)
    resumed = run_stage(tmp_layout, CONFIG, plan, workers=1)
    assert resumed["this_run"]["chunks_processed"] == 1 and resumed["this_run"]["records_processed"] == 2
    for name, table in load_stage_tables(plan).items():
        pd.testing.assert_frame_equal(_sorted(table), _sorted(tables[name]))
    assert run_stage(tmp_layout, CONFIG, plan, workers=1)["this_run"]["chunks_processed"] == 0


def test_independent_runs_produce_identical_outputs(tmp_layout, records, tmp_path):
    other = RunLayout(DataPaths(tmp_layout.paths.raw_dir, tmp_path / "other", tmp_path / "other_results"), "unit")
    outputs = []
    for layout, chunk_size in ((tmp_layout, 2), (other, 4)):
        plan = plan_stage(layout, CONFIG, "baseline", records, chunk_size=chunk_size)
        run_stage(layout, CONFIG, plan, workers=1)
        outputs.append(load_stage_tables(plan))
    for name in TABLES_BY_STAGE["baseline"]:
        frame = outputs[0][name].drop(columns="detail", errors="ignore")
        pd.testing.assert_frame_equal(_sorted(frame), _sorted(outputs[1][name].drop(columns="detail", errors="ignore")))


def test_cache_plan_rejects_mismatched_or_duplicate_record_lists(tmp_layout, records):
    plan_stage(tmp_layout, CONFIG, "baseline", records, chunk_size=2)
    with pytest.raises(CachePlanMismatch):
        plan_stage(tmp_layout, CONFIG, "baseline", records.iloc[:4], chunk_size=2)
    with pytest.raises(CachePlanMismatch):
        plan_stage(tmp_layout, CONFIG, "baseline", records, chunk_size=3)
    assert len(plan_stage(tmp_layout, CONFIG, "baseline", records, chunk_size=3, fresh=True).chunks) == 2
    with pytest.raises(ValueError, match="duplicate"):
        plan_stage(tmp_layout, CONFIG, "baseline", pd.concat([records, records.iloc[:1]]))


def test_stage_cache_keys_track_only_the_relevant_configuration():
    morphology_change = dataclasses.replace(
        CONFIG, features=dataclasses.replace(CONFIG.features, qrs_slope_fraction=0.1)
    )
    filter_change = dataclasses.replace(CONFIG, filters=dataclasses.replace(CONFIG.filters, lowpass_hz=35.0))
    assert stage_cache_key(morphology_change, "baseline") == stage_cache_key(CONFIG, "baseline")
    assert stage_cache_key(morphology_change, "morphology") != stage_cache_key(CONFIG, "morphology")
    assert stage_cache_key(filter_change, "baseline") != stage_cache_key(CONFIG, "baseline")
