"""Diagnostic code parsing, MI label mapping, cohort eligibility and patient-level partitioning."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from ml_engine.config import LabelConfig, SplitConfig
from ml_engine.ptbxl.labels import (
    PRIMARY_COHORT,
    REASON_AGE,
    REASON_MI_UNCERTAIN,
    REASON_NO_DIAGNOSTIC,
    REASON_NORMAL_LOW_LIKELIHOOD,
    REASON_NOT_PURE_NORMAL,
    SENSITIVITY_COHORT,
    apply_cohorts,
    build_label_table,
    mi_statements,
)
from ml_engine.ptbxl.metadata import SCPParseError, clean_demographics, parse_scp_codes
from ml_engine.ptbxl.splits import (
    PatientLeakageError,
    assign_partition,
    build_split_manifest,
    partition_summary,
    verify_patient_separation,
)

LABELS = LabelConfig()

# Miniature scp_statements table with the same structure as the PTB-XL file (diagnostic flag, class, subclass).
STATEMENTS = pd.DataFrame(
    {
        "diagnostic": [True, True, True, True, True, True, False, False],
        "form": [False] * 6 + [False, True],
        "rhythm": [False] * 6 + [True, False],
        "diagnostic_class": ["NORM", "MI", "MI", "MI", "HYP", "STTC", None, None],
        "diagnostic_subclass": ["NORM", "IMI", "AMI", "AMI", "LVH", "STTC", None, None],
    },
    index=pd.Index(["NORM", "IMI", "AMI", "ASMI", "LVH", "NDT", "SR", "LVOLT"], name="scp_code"),
)

# ecg_id: (scp_codes, age, expected primary label, expected negative subtype)
RECORDS = {
    1: ("{'NORM': 100.0, 'SR': 0.0}", 300, 0, "normal_only"),
    2: ("{'IMI': 100.0, 'LVH': 50.0}", 60, 1, None),
    3: ("{'IMI': 35.0, 'NORM': 80.0}", 60, None, None),
    4: ("{'AMI': 50.0}", 60, 1, None),
    5: ("{'LVH': 100.0, 'NDT': 50.0}", 16, 0, "other_abnormal"),
    6: ("{'NORM': 100.0, 'LVOLT': 0.0}", 60, 0, "normal_only"),
    7: ("{'SR': 0.0}", 16, None, None),
    8: ("{'NORM': 100.0, 'NDT': 100.0}", 60, 0, "normal_with_other"),
    9: ("{'NORM': 35.0}", 60, 0, "normal_only"),
    10: ("{'IMI': 100.0, 'ASMI': 15.0}", 60, 1, None),
}


@pytest.fixture
def database() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ecg_id": list(RECORDS),
            "patient_id": [101, 102, 103, 104, 105, 106, 107, 108, 109, 110],
            "strat_fold": [1, 2, 3, 4, 5, 9, 10, 9, 10, 8],
            "scp_codes": [value[0] for value in RECORDS.values()],
            "age": [value[1] for value in RECORDS.values()],
            "sex": [0, 1, 0, 1, 0, 1, 0, 1, 0, 1],
            "height": np.nan,
            "weight": np.nan,
            "filename_lr": [f"records100/00000/{ecg_id:05d}_lr" for ecg_id in RECORDS],
        }
    )


@pytest.fixture
def cohort_frame(database) -> tuple[pd.DataFrame, pd.DataFrame]:
    labels = build_label_table(database, STATEMENTS, LABELS)
    demographics = clean_demographics(database, LABELS)
    frame = labels.merge(database[["ecg_id", "patient_id", "strat_fold", "filename_lr"]], on="ecg_id")
    frame = frame.merge(demographics[["ecg_id", "age_years"]], on="ecg_id")
    return apply_cohorts(frame, LABELS)


# --------------------------------------------------------------------------- SCP code parsing
def test_parse_scp_codes_returns_float_likelihoods():
    assert parse_scp_codes("{'IMI': 100.0, 'SR': 0}") == {"IMI": 100.0, "SR": 0.0}


@pytest.mark.parametrize(
    "text",
    [
        "",
        None,
        float("nan"),
        "{'NORM': 100.0",  # truncated
        "['NORM']",  # not a dictionary
        "{'NORM': True}",  # boolean is not a likelihood
        "{'NORM': 150.0}",  # outside 0-100
        "{'NORM': -1}",
        "{1: 100.0}",  # non-string statement code
        "{'NORM': float('nan')}",  # a call, not a literal
        "__import__('os').system('echo unsafe')",  # code must never be evaluated
    ],
)
def test_parse_scp_codes_rejects_invalid_or_unsafe_values(text):
    with pytest.raises(SCPParseError):
        parse_scp_codes(text)


# --------------------------------------------------------------------------- label mapping
def test_mi_statements_come_from_the_official_diagnostic_class():
    assert mi_statements(STATEMENTS, LABELS) == ["AMI", "ASMI", "IMI"]


def test_label_table_handles_multi_label_records_and_likelihood_thresholds(database):
    table = build_label_table(database, STATEMENTS, LABELS).set_index("ecg_id")
    assert len(table) == len(RECORDS)  # no record is dropped while labelling
    for ecg_id, (_, _, primary, subtype) in RECORDS.items():
        row = table.loc[ecg_id]
        assert pd.isna(row["label_mi_primary"]) if primary is None else row["label_mi_primary"] == primary, ecg_id
        assert pd.isna(row["negative_subtype"]) if subtype is None else row["negative_subtype"] == subtype, ecg_id
    # Coexisting conditions are kept: an MI record with LVH remains positive and lists both superclasses.
    assert table.loc[2, "diagnostic_superclasses"] == "HYP|MI"
    # MI likelihood 35 ("consider") is not a positive and not a negative: the label is left unassigned.
    assert table.loc[3, "label_mi_any"] == 1 and pd.isna(table.loc[3, "label_mi_primary"])
    # Strict label needs likelihood 100; MI at 50 is positive for the primary label only.
    assert table.loc[4, "label_mi_primary"] == 1 and pd.isna(table.loc[4, "label_mi_strict"])
    assert table.loc[10, "mi_max_likelihood"] == 100.0 and table.loc[10, "mi_codes"] == "ASMI|IMI"
    # Form and rhythm statements are not diagnostic: a record with only SR has no diagnostic label at all.
    assert not table.loc[7, "has_diagnostic_statement"] and pd.isna(table.loc[7, "label_mi_any"])
    assert bool(table.loc[6, "pure_normal"]) and not bool(table.loc[8, "pure_normal"])
    assert str(table["label_mi_primary"].dtype) == "Int8"


def test_clean_demographics_treats_age_300_as_censored_90(database):
    database.loc[database["ecg_id"].eq(2), "age"] = 150
    cleaned = clean_demographics(database, LABELS).set_index("ecg_id")
    assert cleaned.loc[1, "age_years"] == 90 and bool(cleaned.loc[1, "age_censored"])
    assert math.isnan(cleaned.loc[2, "age_years"]) and bool(cleaned.loc[2, "age_implausible"])
    assert cleaned.loc[1, "sex"] == "male" and cleaned.loc[2, "sex"] == "female"
    assert database.loc[0, "age"] == 300  # raw column untouched


# --------------------------------------------------------------------------- cohorts and exclusions
def test_primary_cohort_keeps_all_confident_negatives_not_only_normals(cohort_frame):
    frame, _ = cohort_frame
    members = frame[frame[f"in_{PRIMARY_COHORT}"]].set_index("ecg_id")
    assert sorted(members.index) == [1, 2, 4, 6, 8, 9, 10]
    assert members[f"{PRIMARY_COHORT}_label"].to_dict() == {1: 0, 2: 1, 4: 1, 6: 0, 8: 0, 9: 0, 10: 1}


def test_sensitivity_cohort_uses_pure_confident_normals_as_controls(cohort_frame):
    frame, _ = cohort_frame
    members = frame[frame[f"in_{SENSITIVITY_COHORT}"]].set_index("ecg_id")
    assert sorted(members.index) == [1, 2, 4, 6, 10]
    assert set(members.loc[members[f"{SENSITIVITY_COHORT}_label"].eq(0)].index) == {1, 6}


def test_exclusion_manifest_accounts_for_every_record(cohort_frame):
    frame, manifest = cohort_frame
    for cohort in (PRIMARY_COHORT, SENSITIVITY_COHORT):
        included = set(frame.loc[frame[f"in_{cohort}"], "ecg_id"])
        excluded = set(manifest.loc[manifest["cohort"].eq(cohort), "ecg_id"])
        assert included.isdisjoint(excluded) and included | excluded == set(RECORDS)
    primary = manifest[manifest["cohort"].eq(PRIMARY_COHORT)].set_index("ecg_id")
    assert primary.loc[3, "reason_code"] == REASON_MI_UNCERTAIN
    assert primary.loc[5, "reason_code"] == REASON_AGE and primary.loc[5, "stage"] == "population_eligibility"
    # Every applicable reason is kept, in evaluation order, not only the first one.
    assert primary.loc[7, "all_reasons"] == f"{REASON_NO_DIAGNOSTIC}|{REASON_AGE}"
    sensitivity = manifest[manifest["cohort"].eq(SENSITIVITY_COHORT)].set_index("ecg_id")
    assert sensitivity.loc[8, "reason_code"] == REASON_NOT_PURE_NORMAL
    assert sensitivity.loc[9, "reason_code"] == REASON_NORMAL_LOW_LIKELIHOOD
    assert manifest["detail"].str.len().gt(0).all()


# --------------------------------------------------------------------------- patient-level partitions
def test_assign_partition_uses_the_recommended_official_folds():
    folds = pd.Series(range(1, 11))
    assert assign_partition(folds, SplitConfig()).tolist() == ["train"] * 8 + ["validation", "test"]
    with pytest.raises(ValueError, match="unassigned"):
        assign_partition(pd.Series([1, 11]), SplitConfig())
    with pytest.raises(ValueError, match="more than one partition"):
        assign_partition(folds, SplitConfig(train_folds=(1, 2, 3, 4, 5, 6, 7, 8, 9)))


def test_verify_patient_separation_detects_leakage():
    clean = pd.DataFrame({"patient_id": [1, 1, 2, 3], "partition": ["train", "train", "validation", "test"]})
    assert verify_patient_separation(clean)["pairwise_patient_overlap"] == {
        "test&train": 0,
        "test&validation": 0,
        "train&validation": 0,
    }
    leaking = clean.assign(partition=["train", "test", "validation", "test"])
    with pytest.raises(PatientLeakageError):
        verify_patient_separation(leaking)


def test_split_manifest_assigns_cv_folds_only_to_training(cohort_frame):
    frame, _ = cohort_frame
    manifest = build_split_manifest(frame, SplitConfig()).set_index("ecg_id")
    assert manifest.loc[6, "partition"] == "validation" and manifest.loc[7, "partition"] == "test"
    train = manifest["partition"].eq("train")
    assert manifest.loc[train, "cv_fold"].astype(int).eq(manifest.loc[train, "strat_fold"]).all()
    assert manifest.loc[~train, "cv_fold"].isna().all()
    summary = partition_summary(manifest.reset_index())
    assert summary["train"]["records_all"] == 6 and summary["train"][PRIMARY_COHORT]["positive_mi"] == 3
    assert summary["validation"][PRIMARY_COHORT] == {
        "records": 2,
        "patients": 2,
        "positive_mi": 0,
        "negative": 2,
        "positive_fraction": 0.0,
    }


def test_split_manifest_refuses_a_patient_in_two_partitions(cohort_frame):
    frame, _ = cohort_frame
    frame.loc[frame["ecg_id"].eq(7), "patient_id"] = 101  # patient 101 already has a fold-1 record
    with pytest.raises(PatientLeakageError):
        build_split_manifest(frame, SplitConfig())
