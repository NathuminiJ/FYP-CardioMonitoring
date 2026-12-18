"""Automated quality validation of the ML-ready feature tables (Phase 3, prompt section 16).

Every check returns ``pass``, ``warn`` or ``fail`` with details. ``fail`` means the dataset must not be used until
the defect is fixed (the CLI exits with a non-zero status). Missingness and correlation reports are computed on the
training partition only, so that later model-development decisions never use validation or test data.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml_engine.config import ProcessingConfig
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B, PATHWAYS, feature_columns
from ml_engine.pipeline.assemble import ML_READY_FILES, column_roles
from ml_engine.pipeline.io import read_json, utc_now, write_json, write_table
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import log
from ml_engine.ptbxl.labels import COHORTS
from ml_engine.ptbxl.metadata import LABEL_DERIVED_COLUMNS
from ml_engine.ptbxl.splits import PatientLeakageError, assign_partition, verify_patient_separation

PASS, WARN, FAIL = "pass", "warn", "fail"
MISSINGNESS_WARN_FRACTION = 0.5
HIGH_CORRELATION = 0.95
LEAKAGE_CORRELATION = 0.95
LEAKAGE_SEPARATION = 0.95
FORBIDDEN_NAME_TOKENS = ("ecg_id", "patient", "fold", "partition", "label", "scp", "likelihood", "diagnos", "report")

# (feature key, lower, upper, severity). "fail" bounds are mathematical (impossible values); "warn" bounds are
# physiological plausibility limits whose violations are reported for review.
RANGE_RULES: tuple[tuple[str, float, float, str], ...] = (
    ("std_mv", 0.0, np.inf, FAIL),
    ("ptp_mv", 0.0, 65.536, FAIL),
    ("rms_mv", 0.0, np.inf, FAIL),
    ("energy_mv2s", 0.0, np.inf, FAIL),
    ("iqr_mv", 0.0, np.inf, FAIL),
    ("mad_mv", 0.0, np.inf, FAIL),
    ("total_power_mv2", 0.0, np.inf, FAIL),
    ("bp_0p5_5_mv2", 0.0, np.inf, FAIL),
    ("bp_5_15_mv2", 0.0, np.inf, FAIL),
    ("bp_15_40_mv2", 0.0, np.inf, FAIL),
    ("rbp_0p5_5", 0.0, 1.0, FAIL),
    ("rbp_5_15", 0.0, 1.0, FAIL),
    ("rbp_15_40", 0.0, 1.0, FAIL),
    ("spec_entropy", 0.0, 1.0, FAIL),
    ("dom_freq_hz", 0.5, 40.0, FAIL),
    ("spec_centroid_hz", 0.5, 40.0, FAIL),
    ("rpeak_count", 0.0, 60.0, FAIL),
    ("hr_bpm", 30.0, 240.0, FAIL),
    ("rr_mean_ms", 250.0, 2000.0, FAIL),
    ("rr_median_ms", 250.0, 2000.0, FAIL),
    ("rr_min_ms", 250.0, 2000.0, FAIL),
    ("rr_max_ms", 250.0, 2000.0, FAIL),
    ("sdnn_ms", 0.0, 1750.0, FAIL),
    ("rmssd_ms", 0.0, 1750.0, FAIL),
    ("rr_cv", 0.0, 2.0, FAIL),
    ("q_dur_ms", 0.0, 200.0, FAIL),
    ("qrs_dur_ms", 40.0, 200.0, FAIL),
    ("qt_ms", 200.0, 700.0, FAIL),
    ("qtc_bazett_ms", 250.0, 700.0, WARN),
    ("qtc_fridericia_ms", 250.0, 700.0, WARN),
    ("mean_mv", -10.0, 10.0, WARN),
    ("median_mv", -10.0, 10.0, WARN),
    ("q_amp_mv", -10.0, 0.0, FAIL),
    ("r_amp_mv", 0.0, 10.0, FAIL),
    ("s_amp_mv", -10.0, 0.0, FAIL),
    ("st_j0_mv", -3.0, 3.0, WARN),
    ("st_j60_mv", -3.0, 3.0, WARN),
    ("t_amp_mv", -5.0, 5.0, WARN),
    ("p_amp_mv", -2.0, 2.0, WARN),
)

# Medians that must hold if amplitudes are in mV and intervals in ms (a unit error moves them by 10^3).
UNIT_RULES: dict[str, tuple[str, float, float]] = {
    PATHWAY_A: ("II__ptp_mv", 0.3, 6.0),
    PATHWAY_B: ("sl__ptp_mv", 0.3, 6.0),
}
UNIT_RULES_TIMING = {
    PATHWAY_A: (("rhythm__rr_median_ms", 400.0, 1500.0), ("global__qrs_dur_ms", 60.0, 140.0)),
    PATHWAY_B: (("sl__rr_median_ms", 400.0, 1500.0), ("sl__qrs_dur_ms", 50.0, 140.0)),
}


def _key(column: str) -> str:
    return column.split("__", 1)[1] if "__" in column else column


def _check(name: str, status: str, **details) -> dict:
    return {"check": name, "status": status, **details}


def validate_table(table: pd.DataFrame, pathway: str, schema: dict, config: ProcessingConfig) -> list[dict]:
    roles = column_roles(pathway)
    features = roles["feature"]
    checks: list[dict] = []

    expected_columns = [column for role in roles.values() for column in role]
    unexpected = sorted(set(table.columns) - set(expected_columns))
    missing = sorted(set(expected_columns) - set(table.columns))
    checks.append(_check("unexpected_or_missing_columns", FAIL if unexpected or missing else PASS,
                         unexpected=unexpected, missing=missing))  # fmt: skip
    schema_features = schema["roles"]["feature"]
    registry_match = schema_features == features == feature_columns(pathway)
    checks.append(_check("feature_schema_matches_registry", PASS if registry_match else FAIL,
                         n_features=len(features)))  # fmt: skip
    if pathway == PATHWAY_B:
        bad = [column for column in features if not column.startswith("sl__")]
        checks.append(_check("single_lead_schema_only_sl_columns", FAIL if bad else PASS, offending=bad[:10]))
    else:
        bad = [column for column in features if column.startswith("sl__")]
        checks.append(_check("multilead_schema_has_no_single_lead_columns", FAIL if bad else PASS, offending=bad))
    if missing:  # the remaining checks need every column; report the structural failure instead of crashing
        checks.append(_check("content_checks_skipped", FAIL, reason="required columns are missing"))
        return checks

    duplicated_ids = int(table["ecg_id"].duplicated().sum())
    checks.append(_check("duplicate_ecg_id_rows", FAIL if duplicated_ids else PASS, count=duplicated_ids))
    value_duplicates = int(table.duplicated(subset=features, keep=False).sum())
    checks.append(_check("identical_feature_vectors_in_different_records", WARN if value_duplicates else PASS,
                         count=value_duplicates))  # fmt: skip

    missing_ids = {column: int(table[column].isna().sum()) for column in roles["identifier"]}
    checks.append(_check("missing_identifiers", FAIL if any(missing_ids.values()) else PASS, counts=missing_ids))

    wrong_types = [column for column in features if str(table[column].dtype) != "float64"]
    if not pd.api.types.is_integer_dtype(table["ecg_id"]) or not pd.api.types.is_integer_dtype(table["patient_id"]):
        wrong_types.append("ecg_id/patient_id not integer")
    for cohort in COHORTS:
        if table[f"in_{cohort}"].dtype != bool:
            wrong_types.append(f"in_{cohort}")
    checks.append(_check("data_types", FAIL if wrong_types else PASS, offending=wrong_types[:10]))

    values = table[features].to_numpy(dtype=float)
    infinite = int(np.isinf(values).sum())
    checks.append(_check("infinite_values", FAIL if infinite else PASS, count=infinite))

    forbidden = set(roles["identifier"]) | set(roles["split"]) | set(roles["cohort"]) | set(roles["label_context"])
    forbidden |= set(LABEL_DERIVED_COLUMNS) | set(roles["quality_context"]) | set(roles["covariate"])
    overlap = sorted(set(features) & forbidden)
    named = sorted(column for column in features if any(token in column.lower() for token in FORBIDDEN_NAME_TOKENS))
    checks.append(_check("label_leakage_by_name", FAIL if overlap or named else PASS,
                         role_overlap=overlap, suspicious_names=named))  # fmt: skip

    train = table[table["partition"].eq("train")]
    checks.append(_leakage_correlation(train, features))
    checks.append(_partition_check(table, config))
    checks.append(_patient_overlap(table))

    constant = [column for column in features if train[column].nunique(dropna=True) <= 1]
    checks.append(_check("constant_features_train", WARN if constant else PASS, features=constant))
    missing_fraction = train[features].isna().mean()
    excessive = missing_fraction[missing_fraction > MISSINGNESS_WARN_FRACTION]
    checks.append(_check("excessive_missingness_train", WARN if len(excessive) else PASS,
                         threshold=MISSINGNESS_WARN_FRACTION,
                         features={k: round(float(v), 4) for k, v in excessive.items()}))  # fmt: skip
    checks.extend(_range_checks(table, features))
    checks.extend(_unit_checks(table, pathway))
    return checks


def rank_biserial(values: pd.DataFrame, label: pd.Series) -> pd.Series:
    """Rank-biserial correlation (Cliff's delta, 2U / (n1 n0) - 1) of each column with a 0/1 label.

    Computed per column on its non-missing values. Unlike Spearman's rho, whose magnitude against a two-valued
    variable cannot exceed sqrt(3 p (1 - p)) * n / sqrt(n^2 - 1) (about 0.81 at the PTB-XL MI prevalence), it reaches
    +-1 whenever a column separates the two classes completely, which is the signature of a leaked label.
    """
    y = pd.to_numeric(label, errors="coerce")
    keep = y.isin((0, 1))
    ranks = values[keep].rank()
    positive = y[keep].eq(1).to_numpy()
    n1 = ranks[positive].notna().sum()
    n0 = ranks[~positive].notna().sum()
    u1 = ranks[positive].sum() - n1 * (n1 + 1) / 2
    delta = 2 * u1 / (n1 * n0) - 1
    return delta.where((n1 > 0) & (n0 > 0))


def _leakage_correlation(train: pd.DataFrame, features: list[str]) -> dict:
    """Screen for a feature that reproduces the label or an identifier (a sign of leakage, not a result)."""
    flagged = {}
    separation = rank_biserial(train[features], train["primary_mi_vs_rest_label"]).abs().dropna()
    offending = separation[separation > LEAKAGE_SEPARATION]
    if len(offending):
        flagged["primary_mi_vs_rest_label"] = {k: round(float(v), 4) for k, v in offending.items()}
    for target in ("ecg_id", "patient_id"):
        y = pd.to_numeric(train[target], errors="coerce").astype(float)
        mask = y.notna()
        ranks = train.loc[mask, features].rank()
        correlation = ranks.corrwith(y[mask].rank(), method="pearson").abs()
        worst = correlation.dropna()
        offending = worst[worst > LEAKAGE_CORRELATION]
        if len(offending):
            flagged[target] = {k: round(float(v), 4) for k, v in offending.items()}
    return _check("label_or_identifier_leakage_screen_train", FAIL if flagged else PASS,
                  threshold_abs_rank_biserial_label=LEAKAGE_SEPARATION,
                  threshold_abs_spearman_identifiers=LEAKAGE_CORRELATION,
                  max_abs_rank_biserial_label=round(float(separation.max()), 4) if len(separation) else None,
                  flagged=flagged)  # fmt: skip


def _partition_check(table: pd.DataFrame, config: ProcessingConfig) -> dict:
    try:
        expected = assign_partition(table["strat_fold"], config.splits)
    except (TypeError, ValueError) as exc:  # missing or unknown fold numbers
        return _check("partition_assignment", FAIL, detail=str(exc))
    wrong_partition = int((expected != table["partition"]).sum())
    train = table["partition"].eq("train")
    cv_fold = pd.to_numeric(table["cv_fold"], errors="coerce").astype("Float64")
    strat_fold = pd.to_numeric(table["strat_fold"], errors="coerce").astype("Float64")
    cv_ok = bool(cv_fold[train].eq(strat_fold[train]).fillna(False).all() and cv_fold[~train].isna().all())
    status = PASS if wrong_partition == 0 and cv_ok else FAIL
    return _check("partition_assignment", status, wrong_partition=wrong_partition, cv_fold_consistent=cv_ok)


def _patient_overlap(table: pd.DataFrame) -> dict:
    try:
        results = {"all_rows": verify_patient_separation(table)}
        for cohort in COHORTS:
            results[cohort] = verify_patient_separation(table[table[f"in_{cohort}"]])
    except PatientLeakageError as exc:
        return _check("patient_overlap_between_partitions", FAIL, detail=str(exc))
    return _check("patient_overlap_between_partitions", PASS, overlaps=results)


def _range_checks(table: pd.DataFrame, features: list[str]) -> list[dict]:
    checks = []
    for key, low, high, severity in RANGE_RULES:
        columns = [column for column in features if _key(column) == key]
        if not columns:
            continue
        values = table[columns].to_numpy(dtype=float)
        finite = np.isfinite(values)
        outside = finite & ((values < low - 1e-9) | (values > high + 1e-9))
        count = int(outside.sum())
        checks.append(_check(f"range_{key}", severity if count else PASS, bounds=[low, high],
                             violations=count, values_checked=int(finite.sum())))  # fmt: skip
    rbp = [column for column in features if _key(column).startswith("rbp_")]
    if rbp:
        prefixes = sorted({column.rsplit("__", 1)[0] for column in rbp})
        worst = 0.0
        for prefix in prefixes:
            group = table[[column for column in rbp if column.rsplit("__", 1)[0] == prefix]]
            total = group.sum(axis=1, min_count=len(group.columns)).dropna()
            if len(total):
                worst = max(worst, float((total - 1.0).abs().max()))
        checks.append(_check("relative_band_power_sums_to_one", FAIL if worst > 1e-6 else PASS, max_error=worst))
    return checks


def _unit_checks(table: pd.DataFrame, pathway: str) -> list[dict]:
    checks = []
    for column, low, high in (UNIT_RULES[pathway], *UNIT_RULES_TIMING[pathway]):
        median = float(table[column].median())
        status = PASS if low <= median <= high else FAIL
        checks.append(_check(f"unit_consistency_{column}", status, median=round(median, 4), expected=[low, high]))
    return checks


def training_reports(table: pd.DataFrame, pathway: str) -> dict[str, pd.DataFrame]:
    """Missingness and high-correlation reports from the training partition of the primary cohort."""
    features = column_roles(pathway)["feature"]
    train = table[table["partition"].eq("train") & table["in_primary_mi_vs_rest"]]
    missingness = pd.DataFrame(
        {
            "feature_name": features,
            "missing_fraction_train": train[features].isna().mean().to_numpy(),
            "missing_fraction_train_mi": train.loc[train["primary_mi_vs_rest_label"].eq(1), features]
            .isna()
            .mean()
            .to_numpy(),
            "missing_fraction_train_non_mi": train.loc[train["primary_mi_vs_rest_label"].eq(0), features]
            .isna()
            .mean()
            .to_numpy(),
        }
    )
    ranks = train[features].rank()
    correlation = ranks.corr(method="pearson", min_periods=100)
    upper = correlation.where(np.triu(np.ones(correlation.shape, dtype=bool), k=1))
    pairs = upper.stack().rename("spearman_rho").reset_index()
    pairs.columns = ["feature_a", "feature_b", "spearman_rho"]
    pairs = pairs[pairs["spearman_rho"].abs() >= HIGH_CORRELATION].sort_values(
        "spearman_rho", key=lambda s: s.abs(), ascending=False
    )
    return {"missingness": missingness, "high_correlation": pairs.reset_index(drop=True), "correlation": correlation}


def run_validate_features(layout: RunLayout, config: ProcessingConfig) -> dict:
    report: dict = {"generated_at": utc_now(), "subset": layout.subset, "pathways": {}}
    overall = PASS
    for pathway in PATHWAYS:
        name = ML_READY_FILES[pathway]
        table = pd.read_parquet(layout.ml_ready_dir / f"{name}.parquet")
        schema = read_json(layout.ml_ready_dir / f"schema_{name}.json")
        checks = validate_table(table, pathway, schema, config)
        statuses = [check["status"] for check in checks]
        status = FAIL if FAIL in statuses else WARN if WARN in statuses else PASS
        overall = FAIL if FAIL in (overall, status) else WARN if WARN in (overall, status) else PASS
        reports = training_reports(table, pathway)
        write_table(reports["missingness"], layout.reports_dir / f"missingness_train_{name}")
        write_table(reports["high_correlation"], layout.reports_dir / f"high_correlation_pairs_train_{name}")
        report["pathways"][pathway] = {
            "status": status,
            "rows": int(len(table)),
            "n_checks": len(checks),
            "n_pass": statuses.count(PASS),
            "n_warn": statuses.count(WARN),
            "n_fail": statuses.count(FAIL),
            "checks": checks,
            "training_reports": {
                "rows_used": int((table["partition"].eq("train") & table["in_primary_mi_vs_rest"]).sum()),
                "features_missing_over_50pct": int((reports["missingness"]["missing_fraction_train"] > 0.5).sum()),
                "high_correlation_pairs_abs_rho_ge_0_95": int(len(reports["high_correlation"])),
            },
        }
        log(f"[validate-features] {pathway}: {status} ({statuses.count(PASS)} pass, {statuses.count(WARN)} warn, "
            f"{statuses.count(FAIL)} fail)")  # fmt: skip
        for check in checks:
            if check["status"] != PASS:
                log(f"    {check['status'].upper()}: {check['check']}")
    report["status"] = overall
    write_json(layout.reports_dir / "feature_validation_report.json", report)
    return report
