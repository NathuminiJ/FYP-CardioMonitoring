"""Patient-level partitioning using the official PTB-XL stratified folds.

PTB-XL assigns every patient to exactly one of ten folds (``strat_fold``), stratified by diagnosis and other
attributes; folds 9 and 10 contain only records validated by a human cardiologist (Wagner et al. 2020). This
project uses the recommended split:

* folds 1-8: training and grouped cross-validation (``cv_fold`` = ``strat_fold``);
* fold 9: validation (model selection and threshold choice);
* fold 10: held-out test set, untouched until the Phase 4 model and evaluation protocol are frozen.

Because folds are assigned per patient, no patient can appear in two partitions. That property is verified
explicitly rather than assumed (:func:`verify_patient_separation`).
"""

from __future__ import annotations

import pandas as pd

from ml_engine.config import SplitConfig

TRAIN, VALIDATION, TEST = "train", "validation", "test"
PARTITIONS = (TRAIN, VALIDATION, TEST)


class PatientLeakageError(AssertionError):
    """Raised when one patient's records appear in more than one partition."""


def assign_partition(strat_fold: pd.Series, config: SplitConfig) -> pd.Series:
    mapping = {fold: TRAIN for fold in config.train_folds}
    mapping.update({fold: VALIDATION for fold in config.validation_folds})
    mapping.update({fold: TEST for fold in config.test_folds})
    if len(mapping) != len(config.train_folds) + len(config.validation_folds) + len(config.test_folds):
        raise ValueError("a fold is assigned to more than one partition")
    partition = strat_fold.astype(int).map(mapping)
    if partition.isna().any():
        raise ValueError(f"unassigned folds: {sorted(strat_fold[partition.isna()].unique())}")
    return partition


def verify_patient_separation(frame: pd.DataFrame, partition_column: str = "partition") -> dict:
    """Raise :class:`PatientLeakageError` if any patient appears in more than one partition."""
    per_patient = frame.groupby("patient_id")[partition_column].nunique()
    leaking = per_patient[per_patient > 1]
    if not leaking.empty:
        raise PatientLeakageError(f"{len(leaking)} patients span several partitions, e.g. {list(leaking.index[:5])}")
    pairs = {}
    patients = {name: set(group["patient_id"]) for name, group in frame.groupby(partition_column)}
    names = sorted(patients)
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            pairs[f"{first}&{second}"] = len(patients[first] & patients[second])
    return {"patients_in_multiple_partitions": 0, "pairwise_patient_overlap": pairs}


def build_split_manifest(cohort_frame: pd.DataFrame, config: SplitConfig) -> pd.DataFrame:
    """One row per record with its fold, partition, labels, cohort membership and source path."""
    manifest = cohort_frame.copy()
    manifest["partition"] = assign_partition(manifest["strat_fold"], config)
    manifest["cv_fold"] = manifest["strat_fold"].where(manifest["partition"].eq(TRAIN)).astype("Int8")
    columns = [
        "ecg_id",
        "patient_id",
        "strat_fold",
        "partition",
        "cv_fold",
        "label_mi_primary",
        "label_mi_any",
        "label_mi_strict",
        "in_primary_mi_vs_rest",
        "primary_mi_vs_rest_label",
        "in_sensitivity_mi_vs_norm",
        "sensitivity_mi_vs_norm_label",
        "negative_subtype",
        "filename_lr",
    ]
    manifest = manifest[columns].sort_values("ecg_id").reset_index(drop=True)
    verify_patient_separation(manifest)
    return manifest


def partition_summary(manifest: pd.DataFrame) -> dict:
    """Record, patient and class counts per partition, overall and for each cohort."""
    summary: dict = {}
    for partition in PARTITIONS:
        part = manifest[manifest["partition"].eq(partition)]
        entry = {
            "folds": sorted(int(f) for f in part["strat_fold"].unique()),
            "records_all": int(len(part)),
            "patients_all": int(part["patient_id"].nunique()),
        }
        for cohort in ("primary_mi_vs_rest", "sensitivity_mi_vs_norm"):
            members = part[part[f"in_{cohort}"]]
            labels = members[f"{cohort}_label"]
            entry[cohort] = {
                "records": int(len(members)),
                "patients": int(members["patient_id"].nunique()),
                "positive_mi": int(labels.eq(1).sum()),
                "negative": int(labels.eq(0).sum()),
                "positive_fraction": round(float(labels.eq(1).mean()), 4) if len(members) else None,
            }
        summary[partition] = entry
    return summary
