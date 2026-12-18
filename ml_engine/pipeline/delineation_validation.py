"""Agreement of the automatic 100 Hz delineation with the PTB-XL+ GE 12SL measurements.

The 12SL values (Strodthoff et al., 2023) were computed by a commercial algorithm from the 500 Hz recordings, so they
are an external *reference*, not ground truth: part of any disagreement reflects the 100 Hz sampling (10 ms
resolution) used here. They are never model inputs.

Protocol (no test-fold data is touched):

* Calibration: a seeded random sample of training-partition records (folds 1-8). The QRS slope threshold
  (``qrs_slope_fraction``) candidate with the lowest mean absolute error of the multi-lead QRS duration is selected.
* Reporting: every validation-partition record (fold 9). Agreement is reported for all candidates, but the
  selection uses training data only.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from ml_engine.config import GLOBAL_RANDOM_SEED, PTBXL_PLUS_DOI, PTBXL_PLUS_VERSION, ProcessingConfig
from ml_engine.features.extractor import prepare_record
from ml_engine.features.morphology import morphology_features
from ml_engine.features.rhythm import median_rr_s
from ml_engine.pipeline.io import relative_to_project, sha256_file, utc_now, write_json, write_table
from ml_engine.pipeline.layout import FULL, RunLayout
from ml_engine.pipeline.parallel import log, map_tasks
from ml_engine.ptbxl.records import RecordLoadError, load_record

QRS_SLOPE_CANDIDATES = (0.05, 0.08, 0.10, 0.15, 0.20)
TWELVE_SL_FILE = Path("features") / "12sl_features.csv"
TWELVE_SL_COLUMNS = {
    "QRS_Dur_Global": "ref_qrs_ms",
    "QT_Int_Global": "ref_qt_ms",
    "HR_Ventr_Global": "ref_hr_bpm",
    "ST_Amp_II": "ref_st_j0_II_mv",
    "ST_Amp_V2": "ref_st_j0_V2_mv",
}
# (our column, reference column, tolerances for the "within" fractions)
COMPARISONS = {
    "A_qrs_ms": ("ref_qrs_ms", (10.0, 20.0)),
    "B_qrs_ms": ("ref_qrs_ms", (10.0, 20.0)),
    "A_qt_ms": ("ref_qt_ms", (20.0, 40.0)),
    "B_qt_ms": ("ref_qt_ms", (20.0, 40.0)),
    "A_hr_bpm": ("ref_hr_bpm", (2.0, 5.0)),
    "B_hr_bpm": ("ref_hr_bpm", (2.0, 5.0)),
    "A_st_j0_II_mv": ("ref_st_j0_II_mv", (0.05, 0.1)),
    "B_st_j0_II_mv": ("ref_st_j0_II_mv", (0.05, 0.1)),
    "A_st_j0_V2_mv": ("ref_st_j0_V2_mv", (0.05, 0.1)),
}
SELECTION_METRIC = "A_qrs_ms"


def load_twelve_sl(plus_dir: Path) -> pd.DataFrame:
    path = Path(plus_dir) / TWELVE_SL_FILE
    if not path.exists():
        raise FileNotFoundError(
            f"PTB-XL+ 12SL features not found at {path}. Download PTB-XL+ {PTBXL_PLUS_VERSION} (features/) or set "
            "CARDIOMON_PTBXL_PLUS_DIR."
        )
    frame = pd.read_csv(path, usecols=["ecg_id", *TWELVE_SL_COLUMNS])
    if not frame["ecg_id"].is_unique:
        raise ValueError("duplicate ecg_id values in the 12SL feature file")
    return frame.rename(columns=TWELVE_SL_COLUMNS).astype({"ecg_id": "int64"})


def select_records(layout: RunLayout, n_records: int, seed: int = GLOBAL_RANDOM_SEED) -> pd.DataFrame:
    """Seeded training sample (calibration) plus all validation-partition records (reporting); never the test fold."""
    labels = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    split = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")[["ecg_id", "partition"]]
    records = labels[["ecg_id", "filename_lr", "label_mi_primary"]].merge(split, on="ecg_id", validate="one_to_one")
    train = records[records["partition"] == "train"]
    calibration = train.sample(n=min(n_records, len(train)), random_state=seed)
    validation = records[records["partition"] == "validation"]
    selected = pd.concat([calibration, validation], ignore_index=True)
    if (selected["partition"] == "test").any():  # defensive: the test fold must never be used here
        raise AssertionError("test-partition records selected for delineation validation")
    return selected.sort_values("ecg_id").reset_index(drop=True)


def _nan_rows(ecg_id: int, fractions: tuple[float, ...]) -> list[dict]:
    return [{"ecg_id": ecg_id, "qrs_slope_fraction": fraction} for fraction in fractions]


def delineate_record(task: tuple) -> dict:
    """Worker: delineation results of one record for every candidate ``qrs_slope_fraction``."""
    raw_dir, filename_lr, ecg_id, config, fractions = task
    try:
        record = load_record(Path(raw_dir), filename_lr, ecg_id)
        prepared = prepare_record(record, config)
    except (RecordLoadError, ValueError) as exc:
        return {"ecg_id": ecg_id, "rows": _nan_rows(ecg_id, fractions), "error": f"{type(exc).__name__}: {exc}"}
    fs, quality = record.fs_hz, config.quality
    lead_b = config.features.single_lead
    index_b = record.leads.index(lead_b)
    rows = []
    for fraction in fractions:
        features = dataclasses.replace(config.features, qrs_slope_fraction=fraction)
        rr_a = median_rr_s(prepared.consensus, fs, features, quality.rr_min_s, quality.rr_max_s)
        lead_a, global_a, info_a = morphology_features(
            prepared.filtered, record.leads, prepared.usable, prepared.consensus, rr_a, fs, features
        )
        peaks_b = prepared.primary_peaks[lead_b]
        rr_b = median_rr_s(peaks_b, fs, features, quality.rr_min_s, quality.rr_max_s)
        single_b, global_b, info_b = morphology_features(
            prepared.filtered[:, [index_b]],
            [lead_b],
            [prepared.qualities[index_b].usable],
            peaks_b,
            rr_b,
            fs,
            features,
            velocity_leads=(lead_b,),
        )
        rows.append(
            {
                "ecg_id": ecg_id,
                "qrs_slope_fraction": fraction,
                "A_qrs_ms": global_a["qrs_dur_ms"],
                "A_qt_ms": global_a["qt_ms"],
                "A_hr_bpm": 60.0 / rr_a if math.isfinite(rr_a) and rr_a > 0 else math.nan,
                "A_st_j0_II_mv": lead_a["II"]["st_j0_mv"],
                "A_st_j0_V2_mv": lead_a["V2"]["st_j0_mv"],
                "A_status": info_a["status"],
                "B_qrs_ms": global_b["qrs_dur_ms"],
                "B_qt_ms": global_b["qt_ms"],
                "B_hr_bpm": 60.0 / rr_b if math.isfinite(rr_b) and rr_b > 0 else math.nan,
                "B_st_j0_II_mv": single_b[lead_b]["st_j0_mv"],
                "B_status": info_b["status"],
            }
        )
    return {"ecg_id": ecg_id, "rows": rows, "error": None}


def agreement(ours: pd.Series, reference: pd.Series, tolerances: tuple[float, float]) -> dict:
    """Bland-Altman style agreement statistics (ours - reference) over records where both values exist."""
    paired = pd.DataFrame({"ours": ours, "ref": reference}).astype(float)
    total = len(paired)
    paired = paired[np.isfinite(paired["ours"]) & np.isfinite(paired["ref"])]
    result: dict = {"n_records": total, "n_paired": len(paired), "coverage": len(paired) / total if total else None}
    if len(paired) < 3:
        return result
    difference = paired["ours"] - paired["ref"]
    bias, sd = float(difference.mean()), float(difference.std(ddof=1))
    absolute = difference.abs()
    result.update(
        bias=bias,
        sd_difference=sd,
        loa_low=bias - 1.96 * sd,
        loa_high=bias + 1.96 * sd,
        mae=float(absolute.mean()),
        median_absolute_error=float(absolute.median()),
        p90_absolute_error=float(absolute.quantile(0.9)),
        pearson_r=float(stats.pearsonr(paired["ours"], paired["ref"])[0]),
        spearman_rho=float(stats.spearmanr(paired["ours"], paired["ref"])[0]),
        **{f"within_{tolerance:g}": float((absolute <= tolerance).mean()) for tolerance in tolerances},
    )
    return result


def summarise(table: pd.DataFrame) -> dict:
    summary: dict = {}
    for partition, part in table.groupby("partition"):
        summary[partition] = {}
        for fraction, rows in part.groupby("qrs_slope_fraction"):
            entry = {
                name: agreement(rows[name], rows[reference], tolerances)
                for name, (reference, tolerances) in COMPARISONS.items()
            }
            entry["by_primary_label"] = {
                label: {
                    name: agreement(group[name], group[reference], tolerances)
                    for name, (reference, tolerances) in COMPARISONS.items()
                    if name in ("A_qrs_ms", "A_qt_ms", "A_st_j0_V2_mv")
                }
                for label, group in (
                    ("mi", rows[rows["label_mi_primary"] == 1]),
                    ("non_mi", rows[rows["label_mi_primary"] == 0]),
                )
            }
            summary[partition][f"{fraction:g}"] = entry
    return summary


def select_fraction(summary: dict) -> float:
    """Training-partition candidate with the lowest multi-lead QRS duration MAE (ties: smallest fraction)."""
    candidates = summary["train"]
    best = min(candidates, key=lambda key: (candidates[key][SELECTION_METRIC].get("mae", math.inf), float(key)))
    return float(best)


def run_delineation_validation(layout: RunLayout, config: ProcessingConfig, n_records: int, workers: int) -> dict:
    if layout.subset != FULL:
        log("[delineation] uses the dataset-level label and split manifests; running on the full-dataset sample")
    plus_dir = layout.paths.plus_dir
    reference = load_twelve_sl(plus_dir)
    records = select_records(layout, n_records)
    fractions = tuple(sorted({*QRS_SLOPE_CANDIDATES, config.features.qrs_slope_fraction}))
    log(
        f"[delineation] {int((records['partition'] == 'train').sum())} training + "
        f"{int((records['partition'] == 'validation').sum())} validation records, candidates {fractions}"
    )
    tasks = [
        (str(layout.paths.raw_dir), row.filename_lr, int(row.ecg_id), config, fractions)
        for row in records.itertuples(index=False)
    ]
    outputs = map_tasks(delineate_record, tasks, workers, "delineation")
    # map_tasks returns results in completion order, so errors are attributed by the ecg_id each result carries.
    errors = sorted((output["ecg_id"], output["error"]) for output in outputs if output["error"])
    rows = pd.DataFrame([row for output in outputs for row in output["rows"]])
    table = rows.merge(records[["ecg_id", "partition", "label_mi_primary"]], on="ecg_id", validate="many_to_one")
    table = table.merge(reference, on="ecg_id", how="left", validate="many_to_one")
    table = table.sort_values(["qrs_slope_fraction", "ecg_id"]).reset_index(drop=True)

    out_dir = layout.reports_dir / "delineation_validation"
    written = write_table(table, out_dir / "delineation_vs_12sl_records", csv=False)
    summary = summarise(table)
    selected = select_fraction(summary)
    current = config.features.qrs_slope_fraction
    report = {
        "generated_at": utc_now(),
        "reference": {
            "name": f"PTB-XL+ {PTBXL_PLUS_VERSION} GE 12SL global/lead measurements",
            "doi": PTBXL_PLUS_DOI,
            "file_sha256": sha256_file(Path(plus_dir) / TWELVE_SL_FILE),
            "note": "12SL values derive from the 500 Hz signals; ours from the 100 Hz signals (10 ms resolution).",
        },
        "protocol": {
            "calibration_partition": "train (seeded random sample)",
            "reporting_partition": "validation (fold 9, all records)",
            "test_partition_used": False,
            "random_seed": GLOBAL_RANDOM_SEED,
            "n_calibration_records": int((records["partition"] == "train").sum()),
            "n_validation_records": int((records["partition"] == "validation").sum()),
            "selection_metric": f"training MAE of {SELECTION_METRIC} vs QRS_Dur_Global",
            "candidates": list(fractions),
        },
        "configured_qrs_slope_fraction": current,
        "selected_qrs_slope_fraction": selected,
        "configuration_matches_selection": math.isclose(selected, current),
        "records_with_errors": len(errors),
        "errors": [{"ecg_id": ecg_id, "error": error} for ecg_id, error in errors[:50]],
        "agreement": summary,
        "outputs": [relative_to_project(path) for path in written],
    }
    write_json(out_dir / "delineation_validation.json", report)
    if layout.subset == FULL:
        write_json(layout.metrics_dir() / "delineation_validation_summary.json", report)
    train_mae = summary["train"][f"{selected:g}"][SELECTION_METRIC].get("mae")
    validation = summary.get("validation", {}).get(f"{current:g}", {})
    log(
        f"[delineation] selected qrs_slope_fraction={selected:g} (training QRS MAE {train_mae:.1f} ms); "
        f"configured={current}"
    )
    for name in ("A_qrs_ms", "A_qt_ms", "B_qrs_ms", "A_hr_bpm", "A_st_j0_II_mv"):
        entry = validation.get(name, {})
        if entry.get("n_paired"):
            log(
                f"[delineation] validation {name:<15} n={entry['n_paired']:<5} bias={entry['bias']:+.3f} "
                f"MAE={entry['mae']:.3f} LoA=[{entry['loa_low']:+.3f}, {entry['loa_high']:+.3f}] "
                f"r={entry['pearson_r']:.3f}"
            )
    if not math.isclose(selected, current):
        log(
            f"[delineation] NOTE: configured qrs_slope_fraction {current} differs from the training-selected "
            f"{selected}; update FeatureConfig and re-run the morphology stage (only its cache key changes)."
        )
    return report
