"""Dataset validation, label engineering, patient-level split and subset-selection stages.

These stages read only the metadata tables and (for integrity) the raw WFDB files. They never modify the raw dataset.
Every record stays in the outputs; problems are recorded as issues or exclusion reasons rather than dropped.
"""

from __future__ import annotations

from concurrent.futures import as_completed
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.config import (
    DATASET_DOI,
    DATASET_NAME,
    DATASET_VERSION,
    PTBXL_ADC_GAIN,
    PTBXL_FS_HZ,
    PTBXL_LEADS,
    PTBXL_N_SAMPLES,
    PTBXL_UNITS,
    ProcessingConfig,
)
from ml_engine.pipeline.io import read_json, relative_to_project, sha256_file, utc_now, write_json, write_table
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import Progress, log, make_pool
from ml_engine.ptbxl.labels import (
    COHORTS,
    PRIMARY_COHORT,
    apply_cohorts,
    build_label_table,
    label_report,
    likelihood_zero_only,
    superclass_matrix,
)
from ml_engine.ptbxl.metadata import (
    DATABASE_FILE,
    STATEMENTS_FILE,
    annotation_flags,
    clean_demographics,
    load_database,
    load_statements,
    validate_metadata,
)
from ml_engine.ptbxl.records import record_integrity
from ml_engine.ptbxl.splits import build_split_manifest, partition_summary, verify_patient_separation

DESCRIPTIVE_DATABASE_COLUMNS = ("device", "site", "recording_date")


# --------------------------------------------------------------------------------------------------------- validate
def _integrity_batch(raw_dir: str, batch: list[tuple[int, str]]) -> list[dict]:
    return [record_integrity(Path(raw_dir), filename, ecg_id) for ecg_id, filename in batch]


def check_integrity(raw_dir: Path, database: pd.DataFrame, workers: int, batch_size: int = 500) -> pd.DataFrame:
    """Load and verify every WFDB record (header, shape, leads, units, gain, checksums, invalid samples)."""
    items = [
        (int(ecg_id), str(filename))
        for ecg_id, filename in zip(database["ecg_id"], database["filename_lr"], strict=True)
    ]
    batches = [items[start : start + batch_size] for start in range(0, len(items), batch_size)]
    progress = Progress("integrity", len(items))
    rows: list[dict] = []
    if workers <= 1:
        for batch in batches:
            rows.extend(_integrity_batch(str(raw_dir), batch))
            progress.update(len(batch))
    else:
        with make_pool(workers) as pool:
            futures = [pool.submit(partial(_integrity_batch, str(raw_dir)), batch) for batch in batches]
            for future in as_completed(futures):
                result = future.result()
                rows.extend(result)
                progress.update(len(result))
    return pd.DataFrame(rows).sort_values("ecg_id").reset_index(drop=True)


def _distribution(values: pd.Series) -> dict:
    values = pd.to_numeric(values, errors="coerce").dropna()
    if values.empty:
        return {}
    quantiles = values.quantile([0.0, 0.01, 0.25, 0.5, 0.75, 0.99, 1.0])
    keys = ("min", "p01", "p25", "median", "p75", "p99", "max")
    return {key: round(float(value), 4) for key, value in zip(keys, quantiles, strict=True)}


def run_validate(layout: RunLayout, config: ProcessingConfig, workers: int) -> dict:
    raw_dir = layout.paths.raw_dir
    log(f"[validate] dataset: {relative_to_project(raw_dir)}")
    database = load_database(raw_dir)
    statements = load_statements(raw_dir)
    issues = validate_metadata(database, statements, raw_dir)
    integrity = check_integrity(raw_dir, database, workers)

    on_disk = {str(path.relative_to(raw_dir).with_suffix("")) for path in (raw_dir / "records100").glob("*/*_lr.hea")}
    listed = set(database["filename_lr"].astype(str))
    passed = integrity[integrity["integrity_ok"]]
    error_issues = issues[issues["severity"].eq("error")]
    summary = {
        "generated_at": utc_now(),
        "dataset": {
            "name": DATASET_NAME,
            "version": DATASET_VERSION,
            "doi": DATASET_DOI,
            "raw_dir": relative_to_project(raw_dir),
            "file_sha256": {name: sha256_file(raw_dir / name) for name in (DATABASE_FILE, STATEMENTS_FILE)},
        },
        "records_in_database": int(len(database)),
        "unique_ecg_ids": int(database["ecg_id"].nunique()),
        "duplicate_ecg_id_rows": int(database["ecg_id"].duplicated().sum()),
        "unique_patients": int(database["patient_id"].nunique()),
        "record_files_on_disk_records100": len(on_disk),
        "database_rows_without_record_files": len(listed - on_disk),
        "record_files_not_in_database": len(on_disk - listed),
        "scp_statements": {
            "total": int(len(statements)),
            "diagnostic": int(statements["diagnostic"].sum()),
            "form": int(statements["form"].sum()),
            "rhythm": int(statements["rhythm"].sum()),
        },
        "metadata_issues": {
            severity: {str(k): int(v) for k, v in group["check"].value_counts().sort_index().items()}
            for severity, group in issues.groupby("severity")
        },
        "records_with_metadata_errors": int(error_issues["ecg_id"].dropna().nunique()),
        "integrity": {
            "records_checked": int(len(integrity)),
            "passed": int(integrity["integrity_ok"].sum()),
            "failed_by_reason": {
                str(k): int(v) for k, v in integrity["integrity_reason"].dropna().value_counts().sort_index().items()
            },
            "verified_properties_of_passed_records": {
                "sampling_frequency_hz": sorted(float(v) for v in passed["fs_hz"].unique()),
                "samples_per_record": sorted(int(v) for v in passed["n_samples"].unique()),
                "leads_per_record": sorted(int(v) for v in passed["n_leads"].unique()),
                "duration_s": sorted(float(v) for v in passed["duration_s"].unique()),
                "lead_order": list(PTBXL_LEADS),
                "units": PTBXL_UNITS,
                "adc_gain_per_mv": PTBXL_ADC_GAIN,
                "expected": {"fs_hz": PTBXL_FS_HZ, "n_samples": PTBXL_N_SAMPLES, "n_leads": len(PTBXL_LEADS)},
            },
            "checks": [
                "header and data files exist",
                "WFDB header readable",
                "sampling frequency",
                "signal shape and frame count",
                "lead names and order",
                "physical units",
                "ADC gain",
                "16-bit checksum per lead",
                "initial sample per lead",
                "invalid-sample sentinel (-32768) converted to NaN",
            ],
            "records_with_invalid_samples": int((passed["n_invalid_samples"] > 0).sum()),
            "invalid_samples_total": int(passed["n_invalid_samples"].sum()),
            "records_with_nonfinite_samples": int((passed["n_nonfinite_samples"] > 0).sum()),
            "max_abs_amplitude_mv_distribution": _distribution(passed["max_abs_mv"]),
        },
        "folds": {
            str(int(fold)): {
                "records": int(len(group)),
                "patients": int(group["patient_id"].nunique()),
                "validated_by_human_fraction": round(float(group["validated_by_human"].astype(bool).mean()), 4),
            }
            for fold, group in database.groupby("strat_fold")
        },
        "missing_metadata": {
            str(column): int(count) for column, count in database.isna().sum().sort_index().items() if count
        },
    }
    # Per-record problems do not fail the stage: those records are excluded later with a recorded reason. Only
    # dataset-level defects that break traceability (duplicate identifiers) fail validation.
    summary["status"] = "fail" if summary["duplicate_ecg_id_rows"] else "pass"
    summary["status_rule"] = (
        "fail only for dataset-level defects (duplicate ecg_id); per-record metadata or integrity failures are "
        "listed here and excluded per record with a reason in the exclusion manifest"
    )
    out = layout.validation_dir
    write_table(issues, out / "metadata_issues")
    write_table(integrity, out / "record_integrity")
    write_json(out / "dataset_validation.json", summary)
    log(
        f"[validate] {summary['records_in_database']} records, {summary['unique_patients']} patients, "
        f"integrity passed {summary['integrity']['passed']}, metadata errors in "
        f"{summary['records_with_metadata_errors']} records"
    )
    return summary


# ----------------------------------------------------------------------------------------------------------- labels
def build_record_table(database: pd.DataFrame, statements: pd.DataFrame, config: ProcessingConfig) -> pd.DataFrame:
    """One row per record: identifiers, fold, path, demographics, signal annotations and label attributes."""
    base = pd.DataFrame(
        {
            "ecg_id": database["ecg_id"].astype(int),
            "patient_id": pd.to_numeric(database["patient_id"], errors="coerce").astype("Int64"),
            "strat_fold": pd.to_numeric(database["strat_fold"], errors="coerce").astype("Int8"),
            "filename_lr": database["filename_lr"].astype("object"),
            "validated_by_human": database["validated_by_human"].astype(bool),
        }
    )
    for column in DESCRIPTIVE_DATABASE_COLUMNS:
        if column in database:
            base[column] = database[column].astype("object")
    demographics = clean_demographics(database, config.labels)
    annotations = annotation_flags(database)
    labels = build_label_table(database, statements, config.labels)
    return base.merge(demographics, on="ecg_id").merge(annotations, on="ecg_id").merge(labels, on="ecg_id")


def record_status(layout: RunLayout) -> pd.DataFrame:
    """``metadata_error`` and ``integrity_ok`` per record from the validation stage."""
    issues = pd.read_parquet(layout.validation_dir / "metadata_issues.parquet")
    integrity = pd.read_parquet(layout.validation_dir / "record_integrity.parquet")
    errors = set(issues.loc[issues["severity"].eq("error"), "ecg_id"].dropna().astype(int))
    status = integrity[["ecg_id", "integrity_ok", "integrity_reason", "n_invalid_samples"]].copy()
    status["metadata_error"] = status["ecg_id"].isin(errors)
    return status


def cohort_summary(frame: pd.DataFrame, exclusions: pd.DataFrame) -> dict:
    summary = {}
    for cohort in COHORTS:
        members = frame[frame[f"in_{cohort}"]]
        labels = members[f"{cohort}_label"]
        excluded = exclusions[exclusions["cohort"].eq(cohort)]
        by_reason = excluded.groupby("reason_code")["label_mi_any"].agg(
            total="size", any_mi_statement=lambda s: int((s == 1).sum())
        )
        summary[cohort] = {
            "eligible_records": int(len(members)),
            "eligible_patients": int(members["patient_id"].nunique()),
            "positive_mi": int(labels.eq(1).sum()),
            "negative": int(labels.eq(0).sum()),
            "positive_fraction": round(float(labels.eq(1).mean()), 4) if len(members) else None,
            "excluded_records": int(len(excluded)),
            "excluded_by_first_reason": {
                str(reason): {"records": int(row.total), "with_any_mi_statement": int(row.any_mi_statement)}
                for reason, row in by_reason.iterrows()
            },
        }
    return summary


def run_labels(layout: RunLayout, config: ProcessingConfig) -> dict:
    raw_dir = layout.paths.raw_dir
    database = load_database(raw_dir)
    statements = load_statements(raw_dir)
    records = build_record_table(database, statements, config)
    records = records.merge(record_status(layout), on="ecg_id", how="left", validate="one_to_one")
    records["integrity_ok"] = records["integrity_ok"].fillna(False).astype(bool)
    records["metadata_error"] = records["metadata_error"].fillna(True).astype(bool)
    records, exclusions = apply_cohorts(records, config.labels)

    report = label_report(records, statements, config.labels)
    report["records_with_only_likelihood0_diagnostic"] = int(likelihood_zero_only(database, statements).size)
    report["cohorts_before_signal_quality"] = cohort_summary(records, exclusions)
    report["definitions"] = {
        "positive": f"highest MI statement likelihood >= {config.labels.mi_min_likelihood:g}",
        "negative": "at least one diagnostic SCP statement and no MI statement at any likelihood",
        "ineligible": "only MI statements below the likelihood threshold, or no diagnostic statement",
        "population": f"age >= {config.labels.min_age_years} years (age code 300 = 90+ kept as censored 90)",
        "sensitivity_mi_vs_norm": (
            f"positives as primary; negatives restricted to pure NORM (only diagnostic statement NORM) with "
            f"likelihood >= {config.labels.normal_min_likelihood:g}"
        ),
    }
    report["generated_at"] = utc_now()

    matrix = superclass_matrix(records)
    out = layout.labels_dir
    write_table(records, out / "label_manifest")
    write_table(matrix, out / "superclass_matrix", csv=False)
    write_table(exclusions, out / "pre_signal_exclusions")
    write_json(out / "label_mapping_report.json", report)
    (out / "label_mapping_report.md").write_text(label_report_markdown(report), encoding="utf-8")
    primary = report["cohorts_before_signal_quality"][PRIMARY_COHORT]
    log(
        f"[labels] primary cohort before signal quality: {primary['eligible_records']} records "
        f"({primary['positive_mi']} MI / {primary['negative']} non-MI)"
    )
    return report


def label_report_markdown(report: dict) -> str:
    lines = [
        "# PTB-XL MI label mapping report",
        "",
        f"Generated: {report['generated_at']}. All counts are computed from `ptbxl_database.csv` and "
        "`scp_statements.csv` (PTB-XL 1.0.3); signal-quality exclusions are applied later, per pathway.",
        "",
        "## Definitions",
        "",
    ]
    lines += [f"- **{key}**: {value}" for key, value in report["definitions"].items()]
    lines += ["", "## Label counts (all records)", "", "| Label | Positive | Negative | Unassigned |"]
    lines.append("|---|---|---|---|")
    for key in ("label_mi_primary", "label_mi_any", "label_mi_strict"):
        counts = report[key]
        lines.append(f"| `{key}` | {counts['positive']} | {counts['negative']} | {counts['unassigned']} |")
    lines += ["", "## MI statements (records containing each statement, any likelihood)", "", "| Statement | Records |"]
    lines.append("|---|---|")
    lines += [f"| {code} | {count} |" for code, count in report["records_per_mi_statement"].items()]
    lines += ["", "## Highest MI likelihood per record", "", "| Likelihood | Records |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in report["max_mi_likelihood_distribution"].items()]
    lines += ["", "## Negative-class composition", "", "| Subtype | Records |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in report["negative_subtypes"].items()]
    for cohort, entry in report["cohorts_before_signal_quality"].items():
        lines += [
            "",
            f"## Cohort `{cohort}` before signal-quality exclusion",
            "",
            f"Eligible: {entry['eligible_records']} records from {entry['eligible_patients']} patients "
            f"({entry['positive_mi']} MI, {entry['negative']} non-MI).",
            "",
            "| First exclusion reason | Records | With any MI statement |",
            "|---|---|---|",
        ]
        for reason, counts in entry["excluded_by_first_reason"].items():
            lines.append(f"| {reason} | {counts['records']} | {counts['with_any_mi_statement']} |")
    lines += [
        "",
        "Other counts: records without a diagnostic statement "
        f"{report['records_without_diagnostic_statement']}; records whose diagnostic statements all have likelihood "
        f"0 {report['records_with_only_likelihood0_diagnostic']}.",
        "",
    ]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------------------- splits
def run_splits(layout: RunLayout, config: ProcessingConfig) -> dict:
    records = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    manifest = build_split_manifest(records, config.splits)
    separation = {"all_records": verify_patient_separation(manifest)}
    for cohort in COHORTS:
        separation[cohort] = verify_patient_separation(manifest[manifest[f"in_{cohort}"]])
    summary = {
        "generated_at": utc_now(),
        "scheme": {
            "train_folds": list(config.splits.train_folds),
            "validation_folds": list(config.splits.validation_folds),
            "test_folds": list(config.splits.test_folds),
            "cross_validation": "grouped by official fold within the training partition (cv_fold = strat_fold)",
            "test_policy": "fold 10 is not used for tuning, feature selection, thresholds or preprocessing choices",
        },
        "cohort_membership": "before pathway-specific signal-quality exclusion (final membership: ml_ready tables)",
        "partitions": partition_summary(manifest),
        "patient_separation": separation,
    }
    write_table(manifest, layout.splits_dir / "split_manifest")
    write_json(layout.splits_dir / "split_summary.json", summary)
    for partition, entry in summary["partitions"].items():
        primary = entry[PRIMARY_COHORT]
        log(
            f"[splits] {partition:<10} {entry['records_all']:>6} records {entry['patients_all']:>6} patients | "
            f"primary {primary['records']} ({primary['positive_mi']} MI)"
        )
    return summary


# ----------------------------------------------------------------------------------------------------------- subsets
def select_smoke_subset(
    manifest: pd.DataFrame, seed: int, per_class_per_fold: int = 10, extra: int = 10
) -> pd.DataFrame:
    """Deterministic smoke-test subset: MI and non-MI records from every fold plus noisy and ineligible records.

    The subset exercises every code path (both classes, all partitions, noisy signals, exclusion logic). It is
    used for functional verification only; no performance is measured on it.
    """
    rng = np.random.default_rng(seed)
    chosen: list[int] = []
    reasons: list[str] = []
    eligible = manifest[manifest[f"in_{PRIMARY_COHORT}"]]
    for fold in sorted(eligible["strat_fold"].unique()):
        for label in (1, 0):
            pool = eligible.loc[
                eligible["strat_fold"].eq(fold) & eligible[f"{PRIMARY_COHORT}_label"].eq(label), "ecg_id"
            ].to_numpy()
            take = rng.choice(pool, size=min(per_class_per_fold, pool.size), replace=False)
            chosen += sorted(int(v) for v in take)
            reasons += [f"fold{int(fold)}_{'mi' if label == 1 else 'non_mi'}"] * take.size
    noisy = manifest.loc[manifest["ann_any_noise"] & ~manifest["ecg_id"].isin(chosen), "ecg_id"].to_numpy()
    take = rng.choice(noisy, size=min(extra, noisy.size), replace=False)
    chosen += sorted(int(v) for v in take)
    reasons += ["noise_annotation"] * take.size
    ineligible = manifest.loc[~manifest[f"in_{PRIMARY_COHORT}"] & ~manifest["ecg_id"].isin(chosen), "ecg_id"]
    take = rng.choice(ineligible.to_numpy(), size=min(extra, ineligible.size), replace=False)
    chosen += sorted(int(v) for v in take)
    reasons += ["ineligible_before_signal_processing"] * take.size
    subset = pd.DataFrame({"ecg_id": chosen, "selection_reason": reasons})
    if subset["ecg_id"].duplicated().any():
        raise AssertionError("smoke subset contains duplicate records")
    return subset.merge(manifest[["ecg_id", "filename_lr", "strat_fold"]], on="ecg_id").sort_values("ecg_id")


def records_for_subset(layout: RunLayout, config: ProcessingConfig) -> pd.DataFrame:
    """``ecg_id`` and ``filename_lr`` of the records processed for ``layout.subset`` (saved for traceability)."""
    labels = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    if layout.subset == "full":
        return labels[["ecg_id", "filename_lr"]].sort_values("ecg_id").reset_index(drop=True)
    subset_file = layout.run_dir / "subset_manifest.csv"
    if subset_file.exists():
        subset = pd.read_csv(subset_file)
    else:
        subset = select_smoke_subset(labels, config.random_seed)
        layout.run_dir.mkdir(parents=True, exist_ok=True)
        subset.to_csv(subset_file, index=False)
    return subset[["ecg_id", "filename_lr"]].sort_values("ecg_id").reset_index(drop=True)


def load_stage_summary(path: Path) -> dict | None:
    return read_json(path) if path.exists() else None
