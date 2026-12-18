"""Evaluation of R-peak detection polarity strategies against the PTB-XL+ GE 12SL ventricular rate (TDR-032).

Question: does detecting each lead in its dominant-deflection polarity reduce the beats missed by the NeuroKit2
detector, and does the residual error still depend on the MI label?

Protocol (training partition only; validation and test folds are not touched):

* seeded sample (``random_seed``) of ``n_per_class`` MI and ``n_per_class`` non-MI records of the primary cohort;
* every lead is band-passed with the production filter and detected with the primary detector (refined) using each
  strategy's sign;
* reference: PTB-XL+ 12SL ``HR_Ventr_Global``, computed by the GE 12SL algorithm from the 500 Hz recording. It is an
  external reference, not ground truth. Expected beats in the 10-s record = reference rate x 10 / 60;
* a lead *fails* when |detected - expected| > max(2, 15 % of expected) beats (``missed`` below, ``extra`` above);
  the median-RR heart rate fails when it differs from the reference by more than 10 %.

Strategies: ``as_is`` (feature extraction <= 1.1.0), ``dominant_deflection`` (production rule, NeuroKit2
``ecg_invert``), ``percentile_extreme`` (sign of the larger centred 0.5th / 99.5th percentile) and ``more_beats``
(the polarity giving more detections). The production choice is fixed in ``RPeakConfig``; this module only records
the evidence for it.
"""

from __future__ import annotations

import math
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.config import GLOBAL_RANDOM_SEED, PTBXL_PLUS_DOI, PTBXL_PLUS_VERSION, ProcessingConfig
from ml_engine.pipeline.delineation_validation import TWELVE_SL_FILE, load_twelve_sl
from ml_engine.pipeline.io import relative_to_project, sha256_file, utc_now, write_json, write_table
from ml_engine.pipeline.layout import FULL, RunLayout
from ml_engine.pipeline.parallel import log, map_tasks
from ml_engine.pipeline.st_analysis import select_records
from ml_engine.preprocessing.filters import apply_filter
from ml_engine.preprocessing.rpeaks import RPeakDetectionError, detect_rpeaks, qrs_polarity, refine_peaks
from ml_engine.ptbxl.records import RecordLoadError, load_record

STRATEGIES = ("as_is", "dominant_deflection", "percentile_extreme", "more_beats")
PRODUCTION = "dominant_deflection"
COUNT_TOLERANCE_BEATS = 2.0
COUNT_TOLERANCE_FRACTION = 0.15
HR_TOLERANCE_FRACTION = 0.10


def percentile_sign(lead: np.ndarray) -> int:
    centred = lead - np.median(lead)
    return -1 if -np.percentile(centred, 0.5) > np.percentile(centred, 99.5) else 1


def median_rr_rate(peaks: np.ndarray, fs: float) -> float:
    if peaks.size < 2:
        return math.nan
    return 60.0 / (float(np.median(np.diff(peaks))) / fs)


def evaluate_record(task: tuple) -> dict:
    """Worker: beat counts and heart rates of every lead of one record under every strategy."""
    raw_dir, filename_lr, ecg_id, label, config = task
    try:
        record = load_record(Path(raw_dir), filename_lr, ecg_id)
        filtered = apply_filter(
            record.signal_mv, config.filters, max_missing_fraction=config.quality.max_missing_fraction
        )
    except (RecordLoadError, ValueError) as exc:
        return {"ecg_id": ecg_id, "rows": [], "error": f"{type(exc).__name__}: {exc}"}
    fs, rpeaks = record.fs_hz, config.rpeaks
    rows = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for index, lead in enumerate(record.leads):
            column = filtered[:, index]
            if not np.isfinite(column).all() or np.ptp(column) == 0:
                continue
            try:
                detected = {
                    sign: refine_peaks(
                        column, detect_rpeaks(sign * column, fs, rpeaks.primary_method), fs, rpeaks.refine_window_s
                    )
                    for sign in (1, -1)
                }
            except RPeakDetectionError:
                continue
            signs = {
                "as_is": 1,
                "dominant_deflection": qrs_polarity(column, fs, rpeaks.polarity_window_s),
                "percentile_extreme": percentile_sign(column),
                "more_beats": -1 if detected[-1].size > detected[1].size else 1,
            }
            row: dict[str, object] = {"ecg_id": ecg_id, "label": label, "lead": lead}
            for name, sign in signs.items():
                row[f"{name}__sign"] = sign
                row[f"{name}__n_beats"] = int(detected[sign].size)
                row[f"{name}__hr_bpm"] = median_rr_rate(detected[sign], fs)
            rows.append(row)
    return {"ecg_id": ecg_id, "rows": rows, "error": None}


def _rate(mask: pd.Series) -> float | None:
    return round(float(mask.mean()) * 100.0, 2) if len(mask) else None


def strategy_metrics(table: pd.DataFrame, strategy: str) -> pd.DataFrame:
    """Per-lead-row failure indicators of one strategy (requires ``expected_beats`` and ``ref_hr_bpm``)."""
    error = table[f"{strategy}__n_beats"] - table["expected_beats"]
    tolerance = np.maximum(COUNT_TOLERANCE_BEATS, COUNT_TOLERANCE_FRACTION * table["expected_beats"])
    relative_hr = (table[f"{strategy}__hr_bpm"] - table["ref_hr_bpm"]).abs() / table["ref_hr_bpm"]
    return pd.DataFrame(
        {
            "count_fail": error.abs() > tolerance,
            "missed": error < -tolerance,
            "extra": error > tolerance,
            "hr_fail": ~(relative_hr <= HR_TOLERANCE_FRACTION),
            "inverted": table[f"{strategy}__sign"] < 0,
        }
    )


def summarise(table: pd.DataFrame, single_lead: str) -> dict:
    """Failure rates (% of lead recordings) by strategy, overall, by class, by lead and for the single lead."""
    summary: dict = {}
    for strategy in STRATEGIES:
        flags = strategy_metrics(table, strategy)
        entry = {name: _rate(flags[name]) for name in flags.columns}
        entry["by_class"] = {
            name: {metric: _rate(flags.loc[table["label"] == label, metric]) for metric in flags.columns}
            for name, label in (("mi", 1), ("non_mi", 0))
        }
        lead_b = table["lead"] == single_lead
        entry[f"lead_{single_lead}_by_class"] = {
            name: {metric: _rate(flags.loc[lead_b & (table["label"] == label), metric]) for metric in flags.columns}
            for name, label in (("mi", 1), ("non_mi", 0))
        }
        entry["by_lead"] = {
            str(lead): {
                metric: _rate(flags.loc[table["lead"] == lead, metric]) for metric in ("count_fail", "inverted")
            }
            for lead in table["lead"].unique()
        }
        summary[strategy] = entry
    return summary


BEFORE_SNAPSHOT = "signal_quality_before_fe1.1.0.parquet"


def dataset_comparison(layout: RunLayout, single_lead: str) -> dict | None:
    """Full-dataset single-lead quality and beat counts, feature extraction 1.1.0 (snapshot) vs the current report.

    Uses the primary cohort of the training partition only. Returns ``None`` when either table is missing.
    """
    before_path = layout.reports_dir / "rpeak_polarity" / BEFORE_SNAPSHOT
    after_path = layout.quality_dir / "signal_quality_report.parquet"
    if not before_path.exists() or not after_path.exists():
        return None
    split = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")
    members = split[(split["partition"] == "train") & split["in_primary_mi_vs_rest"].astype(bool)]
    members = members[["ecg_id", "primary_mi_vs_rest_label"]]
    prefix = f"sqi__{single_lead}__"
    columns = ["ecg_id", "sqi_record__consensus_beats", "sqi_record__A_class", prefix + "class", prefix + "n_beats"]
    result: dict = {"partition": "train", "cohort": "primary_mi_vs_rest", "lead": single_lead, "versions": {}}
    for version, path in (("before_fe1.1.0", before_path), ("after_current", after_path)):
        table = members.merge(pd.read_parquet(path, columns=columns), on="ecg_id", validate="one_to_one")
        under = table[prefix + "n_beats"] < 0.8 * table["sqi_record__consensus_beats"]
        entry: dict = {}
        for name, label in (("mi", 1), ("non_mi", 0)):
            group = table["primary_mi_vs_rest_label"] == label
            classes = table.loc[group, prefix + "class"].value_counts(normalize=True).mul(100).round(2)
            record_a = table.loc[group, "sqi_record__A_class"].value_counts(normalize=True).mul(100).round(2)
            entry[name] = {
                "records": int(group.sum()),
                "lead_beats_below_80pct_of_consensus_pct": _rate(under[group]),
                "lead_class_pct": {str(key): float(value) for key, value in classes.sort_index().items()},
                "record_A_class_pct": {str(key): float(value) for key, value in record_a.sort_index().items()},
            }
        result["versions"][version] = entry
    return result


def run_rpeak_polarity(layout: RunLayout, config: ProcessingConfig, n_per_class: int, workers: int) -> dict:
    if layout.subset != FULL:
        log("[rpeak-polarity] uses the dataset-level manifests; running on the full-dataset training sample")
    plus_dir = layout.paths.plus_dir
    reference = load_twelve_sl(plus_dir)[["ecg_id", "ref_hr_bpm"]]
    records = select_records(layout, n_per_class)
    log(
        f"[rpeak-polarity] {len(records)} training records ({n_per_class} per class requested), "
        f"seed {config.random_seed}"
    )
    tasks = [
        (str(layout.paths.raw_dir), row.filename_lr, int(row.ecg_id), int(row.primary_mi_vs_rest_label), config)
        for row in records.itertuples(index=False)
    ]
    outputs = map_tasks(evaluate_record, tasks, workers, "rpeak-polarity")
    errors = sorted((output["ecg_id"], output["error"]) for output in outputs if output["error"])
    table = pd.DataFrame([row for output in outputs for row in output["rows"]])
    table = table.merge(reference, on="ecg_id", how="left", validate="many_to_one")
    without_reference = int(table["ref_hr_bpm"].isna().sum())
    table = table[table["ref_hr_bpm"] > 0].copy()
    table["expected_beats"] = table["ref_hr_bpm"] * 10.0 / 60.0
    table = table.sort_values(["ecg_id", "lead"]).reset_index(drop=True)

    out_dir = layout.reports_dir / "rpeak_polarity"
    written = write_table(table, out_dir / "rpeak_polarity_lead_records", csv=False)
    summary = summarise(table, config.features.single_lead)
    report = {
        "generated_at": utc_now(),
        "question": "Beats missed or added by the primary R-peak detector under each lead-polarity strategy",
        "reference": {
            "name": f"PTB-XL+ {PTBXL_PLUS_VERSION} GE 12SL HR_Ventr_Global",
            "doi": PTBXL_PLUS_DOI,
            "file_sha256": sha256_file(Path(plus_dir) / TWELVE_SL_FILE),
            "note": "External algorithmic reference from the 500 Hz signals, not ground truth.",
        },
        "protocol": {
            "partition": "train (primary cohort)",
            "validation_or_test_used": False,
            "random_seed": GLOBAL_RANDOM_SEED,
            "n_per_class_requested": n_per_class,
            "n_records": int(table["ecg_id"].nunique()),
            "n_lead_recordings": int(len(table)),
            "lead_recordings_without_reference": without_reference,
            "detector": config.rpeaks.primary_method,
            "count_failure_rule": (
                f"|detected - expected| > max({COUNT_TOLERANCE_BEATS:g}, {COUNT_TOLERANCE_FRACTION:g} x expected)"
            ),
            "hr_failure_rule": f"|median-RR rate - reference| > {HR_TOLERANCE_FRACTION:g} x reference",
            "strategies": list(STRATEGIES),
            "production_strategy": config.rpeaks.polarity,
        },
        "records_with_errors": len(errors),
        "errors": [{"ecg_id": ecg_id, "error": error} for ecg_id, error in errors[:50]],
        "results_pct_of_lead_recordings": summary,
        "full_training_partition_before_after": dataset_comparison(layout, config.features.single_lead),
        "outputs": [relative_to_project(path) for path in written],
    }
    write_json(out_dir / "rpeak_polarity_evaluation.json", report)
    if layout.subset == FULL:
        write_json(layout.metrics_dir() / "rpeak_polarity_evaluation.json", report)
    for strategy in STRATEGIES:
        entry = summary[strategy]
        log(
            f"[rpeak-polarity] {strategy:<20} count-fail {entry['count_fail']:5.2f}% (missed {entry['missed']:.2f}%, "
            f"extra {entry['extra']:.2f}%), MI {entry['by_class']['mi']['count_fail']:.2f}% vs non-MI "
            f"{entry['by_class']['non_mi']['count_fail']:.2f}%, inverted {entry['inverted']:.1f}%"
        )
    return report
