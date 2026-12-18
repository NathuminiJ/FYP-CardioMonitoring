"""Assembly of the ML-ready datasets, exclusion manifest, signal-quality report and provenance metadata.

The ML-ready tables keep identifiers, split assignment, cohort labels, covariates and features in separate,
explicitly declared column roles. Only columns with the role ``feature`` are model inputs; the schema files make
that contract machine-checkable for Phase 4.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml_engine.config import (
    DATASET_DOI,
    DATASET_NAME,
    DATASET_VERSION,
    GLOBAL_RANDOM_SEED,
    PIPELINE_VERSION,
    PROCESSED_DATASET_VERSION,
    ProcessingConfig,
)
from ml_engine.features.registry import (
    FEATURE_EXTRACTION_VERSION,
    PATHWAY_A,
    PATHWAY_B,
    STAGE_BASELINE,
    STAGE_MORPHOLOGY,
    feature_columns,
    feature_dictionary,
)
from ml_engine.pipeline.io import (
    environment_info,
    git_commit,
    git_dirty,
    relative_to_project,
    sha256_file,
    utc_now,
    write_json,
    write_table,
)
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import log
from ml_engine.pipeline.runner import load_stage_tables, plan_stage, stage_cache_key, stage_runs, stage_status
from ml_engine.pipeline.stages import records_for_subset
from ml_engine.preprocessing.quality import QUALITY_METHOD
from ml_engine.ptbxl.labels import COHORTS, apply_cohorts

SCHEMA_VERSION = "1.0.0"
ML_READY_FILES = {PATHWAY_A: "pathway_A_multilead", PATHWAY_B: "pathway_B_single_lead"}
QUALITY_CLASS_COLUMN = {PATHWAY_A: "sqi_record__A_class", PATHWAY_B: "sqi_record__B_class"}
ID_COLUMNS = ("ecg_id", "patient_id", "filename_lr")
SPLIT_COLUMNS = ("strat_fold", "partition", "cv_fold")
COHORT_COLUMNS = tuple(column for cohort in COHORTS for column in (f"in_{cohort}", f"{cohort}_label"))
LABEL_CONTEXT_COLUMNS = ("label_mi_any", "label_mi_strict", "mi_max_likelihood", "negative_subtype")
COVARIATE_COLUMNS = ("age_years", "age_censored", "sex")


def column_roles(pathway: str) -> dict[str, list[str]]:
    return {
        "identifier": list(ID_COLUMNS),
        "split": list(SPLIT_COLUMNS),
        "cohort": list(COHORT_COLUMNS),
        "label_context": list(LABEL_CONTEXT_COLUMNS),
        "covariate": list(COVARIATE_COLUMNS),
        "quality_context": [QUALITY_CLASS_COLUMN[pathway]],
        "feature": feature_columns(pathway),
    }


def _plans(layout: RunLayout, config: ProcessingConfig) -> dict:
    records = records_for_subset(layout, config)
    return {stage: plan_stage(layout, config, stage, records) for stage in (STAGE_BASELINE, STAGE_MORPHOLOGY)}


def combine_features(baseline: pd.DataFrame, morphology: pd.DataFrame, pathway: str) -> pd.DataFrame:
    """Join baseline and morphology rows of one pathway and order the columns as in the feature registry."""
    expected = feature_columns(pathway)
    combined = baseline.merge(morphology, on="ecg_id", how="outer", validate="one_to_one")
    actual = [column for column in combined.columns if column != "ecg_id"]
    if set(actual) != set(expected):
        missing, unexpected = sorted(set(expected) - set(actual)), sorted(set(actual) - set(expected))
        raise AssertionError(f"{pathway} schema mismatch: missing {missing[:5]}, unexpected {unexpected[:5]}")
    combined = combined[["ecg_id", *expected]].sort_values("ecg_id").reset_index(drop=True)
    combined[expected] = combined[expected].astype("float64")
    return combined


def pathway_cohorts(
    labels: pd.DataFrame, quality: pd.DataFrame, failures: pd.DataFrame, pathway: str, config: ProcessingConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Final cohort membership for one pathway, adding signal-quality and processing exclusions."""
    frame = labels.merge(quality[["ecg_id", QUALITY_CLASS_COLUMN[pathway]]], on="ecg_id", how="left")
    frame["quality_unusable"] = frame[QUALITY_CLASS_COLUMN[pathway]].eq("unusable")
    frame["processing_failed"] = frame["ecg_id"].isin(set(failures["ecg_id"].astype(int)))
    # apply_cohorts re-evaluates every reason and overwrites the pre-signal in_<cohort>/<cohort>_label columns.
    cohorts, exclusions = apply_cohorts(frame, config.labels)
    exclusions.insert(3, "pathway", pathway)
    return cohorts, exclusions


def run_assemble(layout: RunLayout, config: ProcessingConfig) -> dict:
    plans = _plans(layout, config)
    baseline = load_stage_tables(plans[STAGE_BASELINE])
    morphology = load_stage_tables(plans[STAGE_MORPHOLOGY])
    failures = pd.concat([baseline["failures"], morphology["failures"]], ignore_index=True)
    processed_ids = set(records_for_subset(layout, config)["ecg_id"].astype(int))

    labels = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    labels = labels[labels["ecg_id"].isin(processed_ids)].reset_index(drop=True)
    split = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")[["ecg_id", "partition", "cv_fold"]]
    quality = baseline["quality"].sort_values("ecg_id").reset_index(drop=True)

    features = {
        PATHWAY_A: combine_features(baseline["features_A"], morphology["morph_A"], PATHWAY_A),
        PATHWAY_B: combine_features(baseline["features_B"], morphology["morph_B"], PATHWAY_B),
    }
    written: list = []
    written += write_table(quality, layout.quality_dir / "signal_quality_report")
    written += write_table(morphology["morph_info"].sort_values("ecg_id"), layout.quality_dir / "delineation_info")
    written += write_table(failures.sort_values(["ecg_id", "stage"]), layout.exclusions_dir / "processing_failures")
    for pathway, frame in features.items():
        written += write_table(frame, layout.features_dir / f"{ML_READY_FILES[pathway]}_all_records", csv=False)

    exclusions_all: list[pd.DataFrame] = []
    summaries: dict[str, dict] = {}
    for pathway in (PATHWAY_A, PATHWAY_B):
        cohorts, exclusions = pathway_cohorts(labels, quality, failures, pathway, config)
        exclusions_all.append(exclusions)
        eligible = cohorts[cohorts[[f"in_{cohort}" for cohort in COHORTS]].any(axis=1)]
        table = eligible.merge(split, on="ecg_id", how="left", validate="one_to_one")
        table = table.merge(features[pathway], on="ecg_id", how="left", validate="one_to_one")
        roles = column_roles(pathway)
        ordered = [column for role in roles.values() for column in role]
        table = table[ordered].sort_values("ecg_id").reset_index(drop=True)
        base = layout.ml_ready_dir / ML_READY_FILES[pathway]
        written += write_table(table, base)
        schema = {
            "schema_version": SCHEMA_VERSION,
            "pathway": pathway,
            "file": relative_to_project(base.with_suffix(".parquet")),
            "sha256": sha256_file(base.with_suffix(".parquet")),
            "n_rows": int(len(table)),
            "feature_count": len(roles["feature"]),
            "roles": roles,
            "dtypes": {column: str(dtype) for column, dtype in table.dtypes.items()},
            "model_input_rule": (
                "Only 'feature' columns are ECG model inputs. 'covariate' columns may only be added in an explicitly "
                "declared ablation. Identifier, split, cohort, label_context and quality_context columns must never "
                "be model inputs."
            ),
            "cohort_rule": "Filter rows with in_<cohort> == True and use <cohort>_label as the target.",
            "feature_extraction_version": FEATURE_EXTRACTION_VERSION,
            "processing_cache_keys": {stage: plan.cache_dir.name for stage, plan in plans.items()},
        }
        write_json(layout.ml_ready_dir / f"schema_{ML_READY_FILES[pathway]}.json", schema)
        summaries[pathway] = cohort_partition_counts(table)

    exclusion_manifest = pd.concat(exclusions_all, ignore_index=True).sort_values(["pathway", "cohort", "ecg_id"])
    written += write_table(exclusion_manifest.reset_index(drop=True), layout.exclusions_dir / "exclusion_manifest")
    dictionary = feature_dictionary(config.features)
    written += write_table(dictionary, layout.metadata_dir / "feature_dictionary")
    write_json(layout.metadata_dir / "processing_config.json", config.to_dict())

    statuses = {stage: stage_status(plan) for stage, plan in plans.items()}
    for stage, plan in plans.items():
        statuses[stage]["runs"] = stage_runs(plan)
    dataset_summary = {
        "generated_at": utc_now(),
        "subset": layout.subset,
        "records_processed": len(processed_ids),
        "records_with_processing_failure": int(failures["ecg_id"].nunique()),
        "pathways": summaries,
        "exclusions_by_pathway_cohort_reason": exclusion_counts(exclusion_manifest),
        "quality_exclusions_by_class": quality_exclusions_by_class(exclusion_manifest),
    }
    write_json(layout.metadata_dir / "dataset_summary.json", dataset_summary)
    metadata = {
        "generated_at": utc_now(),
        "dataset": {"name": DATASET_NAME, "version": DATASET_VERSION, "doi": DATASET_DOI},
        "processed_dataset_version": PROCESSED_DATASET_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "feature_extraction_version": FEATURE_EXTRACTION_VERSION,
        "signal_quality_method": QUALITY_METHOD,
        "schema_version": SCHEMA_VERSION,
        "random_seed": GLOBAL_RANDOM_SEED,
        "processing_config_hash": config.stage_hash(),
        "stage_cache_keys": {stage: stage_cache_key(config, stage) for stage in plans},
        "git_commit": git_commit(),
        "git_working_tree_dirty": git_dirty(),
        "environment": environment_info(),
        "subset": layout.subset,
        "record_counts": {
            "processed": len(processed_ids),
            "ml_ready": {pathway: entry["rows"] for pathway, entry in summaries.items()},
            "processing_failures": int(failures["ecg_id"].nunique()),
        },
        "stages": statuses,
        "file_sha256": {relative_to_project(path): sha256_file(path) for path in written},
    }
    write_json(layout.metadata_dir / "processing_metadata.json", metadata)
    for pathway, entry in summaries.items():
        primary = entry["cohorts"]["primary_mi_vs_rest"]["all"]
        log(
            f"[assemble] {pathway}: {entry['rows']} rows, {entry['feature_count']} features | primary cohort "
            f"{primary['records']} records ({primary['positive_mi']} MI / {primary['negative']} non-MI)"
        )
    return dataset_summary


def cohort_partition_counts(table: pd.DataFrame) -> dict:
    features = [column for column in table.columns if column not in _non_feature_columns(table)]
    entry: dict = {"rows": int(len(table)), "feature_count": len(features), "cohorts": {}}
    for cohort in COHORTS:
        members = table[table[f"in_{cohort}"]]
        per_partition = {}
        for name, part in [("all", members), *members.groupby("partition")]:
            labels = part[f"{cohort}_label"]
            per_partition[str(name)] = {
                "records": int(len(part)),
                "patients": int(part["patient_id"].nunique()),
                "positive_mi": int(labels.eq(1).sum()),
                "negative": int(labels.eq(0).sum()),
                "positive_fraction": round(float(labels.eq(1).mean()), 4) if len(part) else None,
            }
        entry["cohorts"][cohort] = per_partition
    return entry


def _non_feature_columns(table: pd.DataFrame) -> set[str]:
    roles = (*ID_COLUMNS, *SPLIT_COLUMNS, *COHORT_COLUMNS, *LABEL_CONTEXT_COLUMNS, *COVARIATE_COLUMNS)
    return set(roles) | {column for column in table.columns if column.startswith("sqi_record__")}


def exclusion_counts(manifest: pd.DataFrame) -> dict:
    counts: dict = {}
    for (pathway, cohort), group in manifest.groupby(["pathway", "cohort"]):
        counts.setdefault(pathway, {})[cohort] = {
            str(reason): int(count) for reason, count in group["reason_code"].value_counts().sort_index().items()
        }
    return counts


def quality_exclusions_by_class(manifest: pd.DataFrame) -> dict:
    """Records excluded only at the signal stages, split by MI annotation, to expose selection bias."""
    signal_stage = manifest[manifest["stage"].isin(["signal_quality", "feature_extraction"])]
    result: dict = {}
    for (pathway, cohort), group in signal_stage.groupby(["pathway", "cohort"]):
        any_mi = group["label_mi_any"]
        result.setdefault(pathway, {})[cohort] = {
            "records": int(len(group)),
            "with_mi_statement": int(any_mi.eq(1).sum()),
            "without_mi_statement": int(any_mi.eq(0).sum()),
            "label_unassigned": int(any_mi.isna().sum()),
        }
    return result


def finite_fraction(frame: pd.DataFrame) -> pd.Series:
    values = frame.to_numpy(dtype=float)
    return pd.Series(np.isfinite(values).mean(axis=0), index=frame.columns)
