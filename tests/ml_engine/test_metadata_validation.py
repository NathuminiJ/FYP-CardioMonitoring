"""Synthetic tests for PTB-XL metadata integrity validation.

The checks here exercise the validation branches that the clean real dataset never triggers. No PTB-XL file is
read; all inputs are small fixtures written to pytest's temporary directory.
"""

from __future__ import annotations

import pandas as pd
import pytest

from ml_engine.config import LabelConfig
from ml_engine.ptbxl import metadata

LABELS = LabelConfig()


def _database() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ecg_id": [1, 2, 3],
            "patient_id": [101, 101, 102],
            "age": [50, 300, 72],
            "sex": [0, 1, 0],
            "scp_codes": ["{'NORM': 100.0}", "{'IMI': 100.0}", "{'NORM': 50.0}"],
            "strat_fold": [1, 1, 2],
            "validated_by_human": [True, True, False],
            "filename_lr": [
                "records100/00000/00001_lr",
                "records100/00000/00002_lr",
                "records100/00000/00003_lr",
            ],
            "baseline_drift": [None, "present", None],
            "static_noise": [None, None, None],
            "burst_noise": [None, None, None],
            "electrodes_problems": [None, None, None],
            "extra_beats": [None, None, "present"],
            "pacemaker": [None, None, None],
        }
    )


@pytest.fixture
def valid_inputs(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True)
    database = _database()
    for name in database["filename_lr"]:
        target = raw_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{name}.hea").write_text("")
        (raw_dir / f"{name}.dat").write_bytes(b"")
    statements = pd.DataFrame(
        {
            "diagnostic": [1.0, 0.0],
            "form": [0.0, 1.0],
            "rhythm": [float("nan"), 0.0],
            "diagnostic_class": ["MI", None],
            "diagnostic_subclass": ["IMI", None],
        },
        index=pd.Index(["IMI", "NORM"], name="scp_code"),
    )
    return database, statements, raw_dir


def test_validate_clean_metadata_reports_no_issues(valid_inputs):
    database, statements, raw_dir = valid_inputs
    issues = metadata.validate_metadata(database, statements, raw_dir)
    assert issues.empty


def test_validate_flags_identifier_and_fold_problems(valid_inputs):
    database, statements, raw_dir = valid_inputs
    database.loc[0, "ecg_id"] = 2  # duplicate with row 1
    database.loc[1, "patient_id"] = float("nan")
    database.loc[2, "patient_id"] = 101  # patient 101 now spans folds 1 and 2
    database.loc[2, "strat_fold"] = 11
    issues = metadata.validate_metadata(database, statements, raw_dir)
    checks = set(issues["check"])
    assert {"ecg_id_duplicate", "patient_in_multiple_folds", "patient_id_missing", "strat_fold_invalid"} <= checks
    assert (issues["severity"] == "error").all()


def test_validate_flags_filename_problems(valid_inputs):
    database, statements, raw_dir = valid_inputs
    database.loc[0, "filename_lr"] = "bad-name"
    database.loc[1, "filename_lr"] = "records100/00000/00003_lr"  # duplicate with row 2 and id mismatch
    (raw_dir / "records100/00000/00003_lr.hea").unlink()  # missing record file
    issues = metadata.validate_metadata(database, statements, raw_dir)
    checks = set(issues["check"])
    assert {
        "filename_invalid",
        "filename_id_mismatch",
        "filename_duplicate",
        "record_file_missing",
    } <= checks


def test_validate_flags_scp_and_demographics_warnings(valid_inputs):
    database, statements, raw_dir = valid_inputs
    database.loc[0, "scp_codes"] = "{'IMI': 150}"
    database.loc[1, "scp_codes"] = "{'ZZZ': 100}"
    database.loc[2, "scp_codes"] = "{}"
    database.loc[2, "age"] = 250
    database.loc[2, "sex"] = 9
    issues = metadata.validate_metadata(database, statements, raw_dir)
    by_check = issues.set_index("check")["severity"].to_dict()
    assert by_check["scp_codes_unparseable"] == "error"
    assert by_check["scp_code_unknown"] == "error"
    assert by_check["scp_codes_empty"] == "warning"
    assert by_check["age_implausible"] == "warning"
    assert by_check["sex_invalid"] == "warning"


def test_load_statements_converts_flags_and_rejects_duplicate_codes(tmp_path):
    path = tmp_path / "scp_statements.csv"
    path.write_text(
        ",diagnostic,form,rhythm,diagnostic_class,diagnostic_subclass\n"
        "IMI,1.0,0.0,,MI,IMI\n"
        "NORM,0.0,1.0,0.0,,\n"
        "NORM,0.0,0.0,1.0,,\n"
    )
    with pytest.raises(ValueError, match="duplicate statement codes"):
        metadata.load_statements(tmp_path)

    path.write_text(
        ",diagnostic,form,rhythm,diagnostic_class,diagnostic_subclass\nIMI,1.0,0.0,,MI,IMI\nNORM,0.0,1.0,0.0,,\n"
    )
    loaded = metadata.load_statements(tmp_path)
    assert bool(loaded.loc["IMI", "diagnostic"]) is True
    assert bool(loaded.loc["IMI", "rhythm"]) is False
    assert bool(loaded.loc["NORM", "form"]) is True
    assert loaded.loc["NORM", "diagnostic_class"] is None
    assert loaded.index.name == "scp_code"


def test_load_database_requires_the_downstream_columns(tmp_path):
    pd.DataFrame({"ecg_id": [1]}).to_csv(tmp_path / "ptbxl_database.csv", index=False)
    with pytest.raises(ValueError, match="missing required columns"):
        metadata.load_database(tmp_path)
    _database().to_csv(tmp_path / "ptbxl_database.csv", index=False)
    assert len(metadata.load_database(tmp_path)) == 3


def test_annotation_flags_and_demographic_bounds():
    flags = metadata.annotation_flags(_database()).set_index("ecg_id")
    assert bool(flags.loc[2, "ann_baseline_drift"]) is True
    assert bool(flags.loc[2, "ann_any_noise"]) is True
    assert bool(flags.loc[3, "ann_extra_beats"]) is True
    assert bool(flags.loc[3, "ann_any_noise"]) is False

    database = _database()
    database["height"] = [30, 170, 300]
    database["weight"] = [1, 70, 400]
    cleaned = metadata.clean_demographics(database, LABELS).set_index("ecg_id")
    assert cleaned.loc[2, "age_years"] == 90
    assert bool(cleaned.loc[2, "age_censored"]) is True
    assert cleaned.loc[1, "sex"] == "male"
    assert pd.isna(cleaned.loc[1, "height_cm"])
    assert pd.isna(cleaned.loc[3, "weight_kg"])
    assert cleaned.loc[2, "height_cm"] == 170
    assert cleaned.loc[2, "weight_kg"] == 70
