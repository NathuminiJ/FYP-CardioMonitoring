"""Feature-table quality assurance: every check must pass on a consistent table and fail on a specific defect.

SYNTHETIC TEST FIXTURES: the tables are built by running the real extractor on synthetic WFDB records (varied heart
rate, amplitude and ST level) and attaching synthetic identifiers, folds and labels. The labels are arbitrary; the
tests check the QA logic, not any relationship between features and myocardial infarction.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml_engine.config import ProcessingConfig
from ml_engine.features.extractor import extract_record
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B
from ml_engine.pipeline.assemble import ML_READY_FILES, column_roles, combine_features
from ml_engine.pipeline.feature_qa import FAIL, PASS, WARN, rank_biserial, training_reports, validate_table
from ml_engine.ptbxl.splits import assign_partition

CONFIG = ProcessingConfig()
N_RECORDS = 20


@pytest.fixture(scope="module")
def tables(tmp_path_factory, write_record, synthetic_twelve_lead) -> dict[str, pd.DataFrame]:
    """Valid ML-ready tables for both pathways (16 training, 2 validation and 2 test records)."""
    raw = tmp_path_factory.mktemp("raw")
    rng = np.random.default_rng(7)
    heart_rate = rng.permutation(np.linspace(52, 110, N_RECORDS))
    amplitude = rng.permutation(np.linspace(0.8, 1.6, N_RECORDS))
    st_shift = rng.permutation(np.r_[np.zeros(N_RECORDS // 2), np.linspace(0.05, 0.2, N_RECORDS // 2)])
    rows: dict[str, list[dict]] = {"features_A": [], "features_B": [], "morph_A": [], "morph_B": []}
    for index in range(N_RECORDS):
        ecg_id = 101 + index
        signal = synthetic_twelve_lead(
            hr_bpm=heart_rate[index], amplitude_mv=amplitude[index], noise_mv=0.015, seed=index,
            st_shift_mv=st_shift[index],
        )  # fmt: skip
        filename = write_record(raw, ecg_id, signal)
        for stage in ("baseline", "morphology"):
            output = extract_record(raw, filename, ecg_id, CONFIG, stage)
            assert output["failures"] == []
            for table in rows:
                rows[table].extend(output.get(table, []))
    label = rng.permutation(np.r_[np.ones(6), np.zeros(N_RECORDS - 6)]).astype(int)
    strat_fold = pd.array(np.tile(np.arange(1, 11), 2), dtype="Int8")
    meta = pd.DataFrame({"ecg_id": np.arange(101, 101 + N_RECORDS, dtype="int64")})
    meta["patient_id"] = pd.array(meta["ecg_id"] + 5000, dtype="Int64")
    meta["filename_lr"] = pd.Series([f"records100/00000/{i:05d}_lr" for i in meta["ecg_id"]], dtype="str")
    meta["strat_fold"] = strat_fold
    meta["partition"] = assign_partition(meta["strat_fold"], CONFIG.splits).astype("str")
    meta["cv_fold"] = meta["strat_fold"].where(meta["partition"].eq("train")).astype("Int8")
    for cohort in ("primary_mi_vs_rest", "sensitivity_mi_vs_norm"):
        meta[f"in_{cohort}"] = True
        meta[f"{cohort}_label"] = pd.array(label, dtype="Int8")
    meta["label_mi_any"] = pd.array(label, dtype="Int8")
    meta["label_mi_strict"] = pd.array(label, dtype="Int8")
    meta["mi_max_likelihood"] = np.where(label == 1, 100.0, np.nan)
    meta["negative_subtype"] = pd.Series(np.where(label == 1, None, "normal_only"), dtype="str")
    meta["age_years"] = rng.integers(30, 85, N_RECORDS).astype(float)
    meta["age_censored"] = False
    meta["sex"] = pd.Series(np.where(rng.random(N_RECORDS) < 0.5, "female", "male"), dtype="str")
    tables = {}
    for pathway, quality_column in ((PATHWAY_A, "sqi_record__A_class"), (PATHWAY_B, "sqi_record__B_class")):
        features = combine_features(
            pd.DataFrame(rows[f"features_{pathway[0]}"]), pd.DataFrame(rows[f"morph_{pathway[0]}"]), pathway
        )
        frame = meta.assign(**{quality_column: pd.Series(["good"] * N_RECORDS, dtype="str")})
        tables[pathway] = frame.merge(features, on="ecg_id", validate="one_to_one")
    return tables


def _checks(table: pd.DataFrame, pathway: str = PATHWAY_B, schema: dict | None = None) -> dict[str, dict]:
    schema = schema or {"roles": column_roles(pathway)}
    return {check["check"]: check for check in validate_table(table, pathway, schema, CONFIG)}


@pytest.mark.parametrize("pathway", [PATHWAY_A, PATHWAY_B])
def test_a_consistent_table_passes_every_check(tables, pathway):
    checks = _checks(tables[pathway], pathway)
    assert [name for name, check in checks.items() if check["status"] == FAIL] == []
    for name in ("feature_schema_matches_registry", "label_leakage_by_name", "patient_overlap_between_partitions",
                 "partition_assignment", "duplicate_ecg_id_rows", "infinite_values", "data_types"):  # fmt: skip
        assert checks[name]["status"] == PASS, name
    assert all(check["status"] == PASS for name, check in checks.items() if name.startswith("unit_consistency"))
    assert ML_READY_FILES[pathway].startswith(f"pathway_{pathway}")


def _leak_label(table: pd.DataFrame) -> pd.DataFrame:
    noise = np.random.default_rng(0).normal(0, 0.05, len(table))
    return table.assign(sl__median_mv=table["primary_mi_vs_rest_label"].astype(float) * 0.5 + noise)


def _shared_patient(table: pd.DataFrame) -> pd.DataFrame:
    table = table.copy()
    validation_row = table.index[table["partition"].eq("validation")][0]
    table.loc[validation_row, "patient_id"] = table.loc[table["partition"].eq("train"), "patient_id"].iloc[0]
    return table


def _test_record_in_training(table: pd.DataFrame) -> pd.DataFrame:
    table = table.copy()
    table.loc[table["partition"].eq("test"), "partition"] = "train"
    return table


def _set(column: str, value: float, row: int = 3):
    return lambda table: table.assign(**{column: table[column].where(table.index != row, value)})


DEFECTS = {
    "duplicate_ecg_id_rows": lambda t: pd.concat([t, t.iloc[[0]]], ignore_index=True),
    "infinite_values": _set("sl__rms_mv", np.inf),
    "unexpected_or_missing_columns": lambda t: t.assign(label_copy=t["primary_mi_vs_rest_label"]),
    "missing_identifiers": lambda t: t.assign(filename_lr=t["filename_lr"].where(t.index != 0, None)),
    "data_types": lambda t: t.astype({"sl__rms_mv": "float32"}),
    "label_or_identifier_leakage_screen_train": _leak_label,
    "patient_overlap_between_partitions": _shared_patient,
    "partition_assignment": _test_record_in_training,
    "unit_consistency_sl__ptp_mv": lambda t: t.assign(sl__ptp_mv=t["sl__ptp_mv"] * 1000),  # microvolts
    "range_qrs_dur_ms": _set("sl__qrs_dur_ms", 500.0),
    "range_hr_bpm": _set("sl__hr_bpm", 400.0),
    "relative_band_power_sums_to_one": lambda t: t.assign(sl__rbp_5_15=t["sl__rbp_5_15"] + 0.2),
}


@pytest.mark.parametrize("check", sorted(DEFECTS))
def test_each_defect_is_detected_by_its_check(tables, check):
    checks = _checks(DEFECTS[check](tables[PATHWAY_B]))
    assert checks[check]["status"] == FAIL


def test_leakage_screen_detects_a_continuous_perfect_separator():
    """Regression test: |Spearman rho| with a 0/1 label is bounded near sqrt(3p(1-p)) and missed this leak."""
    label = pd.Series(np.r_[np.ones(30), np.zeros(70)])
    separator = pd.DataFrame({"x": label * 2 + np.random.default_rng(1).normal(0, 0.3, 100)})
    separator.loc[label.eq(1), "x"] += 1.5  # complete separation of the two classes
    spearman = separator["x"].rank().corr(label.rank())
    bound = np.sqrt(3 * 0.3 * 0.7) * 100 / np.sqrt(100**2 - 1)  # exact maximum for n = 100 untied ranks
    assert abs(spearman) == pytest.approx(bound, abs=1e-9) and abs(spearman) < 0.95
    assert rank_biserial(separator, label)["x"] == pytest.approx(1.0)
    assert rank_biserial(-separator, label)["x"] == pytest.approx(-1.0)
    unrelated = pd.DataFrame({"x": np.tile([1.0, 2.0], 50)})
    assert rank_biserial(unrelated, label)["x"] == pytest.approx(0.0, abs=0.05)


def test_identifier_reproducing_feature_is_flagged(tables):
    table = tables[PATHWAY_B]
    checks = _checks(table.assign(sl__mean_mv=table["ecg_id"].astype(float) / 1e4))
    flagged = checks["label_or_identifier_leakage_screen_train"]
    assert flagged["status"] == FAIL and "sl__mean_mv" in flagged["flagged"]["ecg_id"]


def test_schema_and_structure_defects_fail_without_crashing(tables):
    table = tables[PATHWAY_B]
    reordered = {"roles": {**column_roles(PATHWAY_B), "feature": column_roles(PATHWAY_B)["feature"][::-1]}}
    assert _checks(table, schema=reordered)["feature_schema_matches_registry"]["status"] == FAIL
    for column in ("sex", "sl__qt_ms"):
        checks = _checks(table.drop(columns=column))
        assert checks["unexpected_or_missing_columns"]["missing"] == [column]
        assert checks["content_checks_skipped"]["status"] == FAIL
    unknown_fold = table.assign(strat_fold=table["strat_fold"].where(table.index != 0, 11))
    assert _checks(unknown_fold)["partition_assignment"]["status"] == FAIL


def test_plausibility_and_review_warnings_do_not_fail(tables):
    table = tables[PATHWAY_B].copy()
    table["sl__qtc_bazett_ms"] = table["sl__qtc_bazett_ms"].where(table.index != 2, 720.0)
    table["sl__rmssd_ms"] = 1.0
    train = table.index[table["partition"].eq("train")]
    table.loc[train[:10], "sl__t_amp_mv"] = np.nan
    checks = _checks(table)
    assert checks["range_qtc_bazett_ms"]["status"] == WARN
    assert (
        checks["constant_features_train"]["status"] == WARN
        and "sl__rmssd_ms" in checks["constant_features_train"]["features"]
    )
    assert checks["excessive_missingness_train"]["features"] == {"sl__t_amp_mv": 0.625}
    assert FAIL not in {check["status"] for check in checks.values()}


def test_training_reports_ignore_validation_and_test_rows(tables):
    table = tables[PATHWAY_B]
    held_out = ~table["partition"].eq("train")
    altered = table.copy()
    altered.loc[held_out, "sl__qt_ms"] = np.nan
    altered.loc[held_out, "sl__hr_bpm"] = 999.0
    before, after = training_reports(table, PATHWAY_B), training_reports(altered, PATHWAY_B)
    pd.testing.assert_frame_equal(before["missingness"], after["missingness"])
    pd.testing.assert_frame_equal(before["correlation"], after["correlation"])
    assert before["missingness"]["feature_name"].tolist() == column_roles(PATHWAY_B)["feature"]
