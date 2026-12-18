"""Filter-effect experiment: how much does high-pass filtering change the measured ST-segment deviation?

ST deviation is MI-relevant morphology, and high-pass filters can distort it (Kligfield et al., 2007, recommend
0.05 Hz, or up to 0.67 Hz for zero-phase filters). This experiment measures the change that each candidate filter
makes to ST-J0 and ST-J60 relative to a diagnostic-bandwidth reference, using the same measurement code as the
feature pipeline.

Protocol (training partition only; the validation and test folds are not used):

* A seeded random sample of ``n_per_class`` MI and ``n_per_class`` non-MI records of the primary cohort.
* R peaks: the pipeline consensus peaks, computed once, so every variant averages exactly the same beats.
* Reference: zero-phase 0.05 Hz high-pass (the diagnostic low-frequency limit) with the pipeline low-pass.
* QRS onset/offset (and so the J point and J + 60 ms) come from the reference templates and are shared by every
  variant, so the differences reflect amplitude distortion rather than moved boundaries. A causal filter also
  delays the waveform; its templates are aligned to the reference by cross-correlation (lag recorded) first.
* ST is measured relative to each variant's own PR-segment baseline, exactly as in the pipeline, for every lead
  whose reference template is reliable.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.config import GLOBAL_RANDOM_SEED, FilterConfig, ProcessingConfig
from ml_engine.features.extractor import prepare_record
from ml_engine.features.morphology import (
    QRS_PLAUSIBLE_MS,
    VELOCITY_LEADS,
    BeatTemplates,
    Delineation,
    build_templates,
    lead_morphology,
    qrs_boundaries,
)
from ml_engine.features.rhythm import median_rr_s
from ml_engine.pipeline.io import relative_to_project, utc_now, write_json, write_table
from ml_engine.pipeline.layout import FULL, RunLayout
from ml_engine.pipeline.parallel import log, map_tasks
from ml_engine.preprocessing.filters import apply_filter
from ml_engine.ptbxl.records import ECGRecord, RecordLoadError, load_record

REFERENCE = "hp0.05_zero_phase_reference"
ST_MEASURES = ("st_j0", "st_j60")
DELTA_THRESHOLDS_MV = (0.05, 0.1)
ST_CATEGORY_MV = 0.1  # 1 mm at standard gain: the conventional ST elevation/depression magnitude
MAX_ALIGNMENT_LAG_S = 0.05
ALIGNMENT_WINDOW_S = 0.15


def filter_variants(filters: FilterConfig) -> dict[str, FilterConfig]:
    """Reference first, then the variants compared with it (all share the pipeline low-pass)."""
    pipeline = f"hp{filters.highpass_hz:g}_zero_phase_pipeline"
    causal = f"hp{filters.highpass_hz:g}_causal_streaming"
    variants = {
        REFERENCE: dataclasses.replace(filters, highpass_hz=0.05, zero_phase=True),
        "lowpass_only_no_highpass": dataclasses.replace(filters, highpass_hz=None, zero_phase=True),
        pipeline: filters,
        causal: dataclasses.replace(filters, zero_phase=False),
    }
    for cutoff in (0.67, 1.0):
        if not math.isclose(cutoff, filters.highpass_hz or 0.0):
            variants[f"hp{cutoff:g}_zero_phase"] = dataclasses.replace(filters, highpass_hz=cutoff, zero_phase=True)
    return variants


def select_records(layout: RunLayout, n_per_class: int, seed: int = GLOBAL_RANDOM_SEED) -> pd.DataFrame:
    labels = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    split = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")[["ecg_id", "partition"]]
    records = labels[["ecg_id", "filename_lr", "in_primary_mi_vs_rest", "primary_mi_vs_rest_label"]].merge(
        split, on="ecg_id", validate="one_to_one"
    )
    eligible = records[(records["partition"] == "train") & records["in_primary_mi_vs_rest"].astype(bool)]
    parts = []
    for label in (1, 0):
        pool = eligible[eligible["primary_mi_vs_rest_label"].astype(int) == label]
        parts.append(pool.sample(n=min(n_per_class, len(pool)), random_state=seed))
    selected = pd.concat(parts, ignore_index=True)
    if (selected["partition"] != "train").any():  # defensive: only training records may inform preprocessing
        raise AssertionError("non-training records selected for the filter-effect experiment")
    return selected.sort_values("ecg_id").reset_index(drop=True)


def alignment_lag(reference: np.ndarray, variant: np.ndarray, leads: list[int], center: int, fs: float) -> int:
    """Integer lag (samples) that best aligns ``variant`` with ``reference`` around the QRS complex."""
    max_lag = int(round(MAX_ALIGNMENT_LAG_S * fs))
    half = int(round(ALIGNMENT_WINDOW_S * fs))
    low, high = center - half, center + half
    if low - max_lag < 0 or high + max_lag >= reference.shape[1]:
        return 0
    best_lag, best_score = 0, -math.inf
    for lag in range(-max_lag, max_lag + 1):
        scores = []
        for lead in leads:
            a = reference[lead, low : high + 1]
            b = variant[lead, low + lag : high + lag + 1]
            if np.isfinite(a).all() and np.isfinite(b).all() and a.std() > 0 and b.std() > 0:
                scores.append(float(np.corrcoef(a, b)[0, 1]))
        score = float(np.mean(scores)) if scores else -math.inf
        if score > best_score + 1e-12:
            best_lag, best_score = lag, score
    return best_lag


@dataclass
class VariantTemplates:
    """Median-beat templates of one record under every filter variant plus the shared reference delineation."""

    record: ECGRecord
    templates: dict[str, BeatTemplates]
    rr_s: float
    status: str
    delineation: Delineation | None = None
    reliable: list[int] = field(default_factory=list)
    velocity: list[int] = field(default_factory=list)


def variant_templates(raw_dir: Path, filename_lr: str, ecg_id: int, config: ProcessingConfig) -> VariantTemplates:
    record = load_record(Path(raw_dir), filename_lr, ecg_id)
    prepared = prepare_record(record, config)
    fs, features, quality = record.fs_hz, config.features, config.quality
    peaks = prepared.consensus
    rr_s = median_rr_s(peaks, fs, features, quality.rr_min_s, quality.rr_max_s)
    templates = {}
    for name, filters in filter_variants(config.filters).items():
        filtered = apply_filter(record.signal_mv, filters, max_missing_fraction=quality.max_missing_fraction)
        templates[name] = build_templates(filtered, peaks, fs, features, prepared.usable)
    result = VariantTemplates(record, templates, rr_s, "ok")
    reference = templates[REFERENCE]
    if reference.status != "ok":
        result.status = f"reference_{reference.status}"
        return result
    result.reliable = [index for index in range(len(record.leads)) if reference.reliable[index]]
    result.velocity = [index for index in result.reliable if record.leads[index] in VELOCITY_LEADS] or result.reliable
    delineation = qrs_boundaries(reference.templates[result.velocity], reference.center, fs, features)
    qrs_ms = (delineation.offset - delineation.onset) / fs * 1000.0
    if delineation.status == "no_qrs_slope" or not QRS_PLAUSIBLE_MS[0] <= qrs_ms <= QRS_PLAUSIBLE_MS[1]:
        result.status = "reference_qrs_not_delineated"
        return result
    result.delineation = delineation
    return result


def aligned_delineation(result: VariantTemplates, variant: str) -> tuple[Delineation, int]:
    """The reference delineation shifted by the variant's alignment lag (zero for zero-phase variants)."""
    reference = result.templates[REFERENCE]
    lag = alignment_lag(
        reference.templates,
        result.templates[variant].templates,
        result.velocity,
        reference.center,
        result.record.fs_hz,
    )
    base = result.delineation
    return Delineation(base.onset + lag, base.offset + lag, base.status), lag


def analyse_record(task: tuple) -> dict:
    """Worker: ST-J0/J60 of one record under every filter variant (long format rows)."""
    raw_dir, filename_lr, ecg_id, label, config = task
    try:
        result = variant_templates(Path(raw_dir), filename_lr, ecg_id, config)
    except (RecordLoadError, ValueError) as exc:
        return {"ecg_id": ecg_id, "status": "load_or_prepare_failed", "detail": str(exc), "rows": []}
    if result.status != "ok":
        return {"ecg_id": ecg_id, "status": result.status, "detail": "", "rows": []}
    fs, features, rr_s = result.record.fs_hz, config.features, result.rr_s
    reference = result.templates[REFERENCE]
    reference_st = {
        index: lead_morphology(reference.templates[index], result.delineation, reference.center, rr_s, fs, features)[0]
        for index in result.reliable
    }
    rows = []
    for name, variant in result.templates.items():
        if name == REFERENCE:
            continue
        shifted, lag = aligned_delineation(result, name)
        for index in result.reliable:
            template = variant.templates[index]
            if not np.isfinite(template).all():
                continue
            values, _ = lead_morphology(template, shifted, reference.center, rr_s, fs, features)
            rows.append(
                {
                    "ecg_id": ecg_id,
                    "label": label,
                    "variant": name,
                    "lead": result.record.leads[index],
                    "alignment_lag_samples": lag,
                    "variant_template_reliable": bool(variant.reliable[index]),
                    **{f"{m}_mv": values[f"{m}_mv"] for m in ST_MEASURES},
                    **{f"ref_{m}_mv": reference_st[index][f"{m}_mv"] for m in ST_MEASURES},
                }
            )
    return {"ecg_id": ecg_id, "status": "ok", "detail": "", "rows": rows}


def _category(values: pd.Series) -> np.ndarray:
    return np.select([values >= ST_CATEGORY_MV, values <= -ST_CATEGORY_MV], [1, -1], 0)


def delta_statistics(frame: pd.DataFrame, measure: str) -> dict:
    paired = frame[[f"{measure}_mv", f"ref_{measure}_mv"]].dropna()
    if paired.empty:
        return {"n": 0}
    delta = paired[f"{measure}_mv"] - paired[f"ref_{measure}_mv"]
    absolute = delta.abs()
    changed = _category(paired[f"{measure}_mv"]) != _category(paired[f"ref_{measure}_mv"])
    result = {
        "n": int(delta.size),
        "median_delta_mv": float(delta.median()),
        "mean_delta_mv": float(delta.mean()),
        "sd_delta_mv": float(delta.std(ddof=1)) if delta.size > 1 else math.nan,
        "median_abs_delta_mv": float(absolute.median()),
        "p95_abs_delta_mv": float(absolute.quantile(0.95)),
        "max_abs_delta_mv": float(absolute.max()),
        "category_change_fraction": float(changed.mean()),
    }
    for threshold in DELTA_THRESHOLDS_MV:
        result[f"fraction_abs_delta_gt_{threshold:g}_mv"] = float((absolute > threshold).mean())
    return result


def summarise(table: pd.DataFrame) -> dict:
    summary: dict = {}
    for variant, group in table.groupby("variant", sort=False):
        entry: dict = {"alignment_lag_samples": group.groupby("ecg_id")["alignment_lag_samples"].first()}
        entry["alignment_lag_samples"] = {
            str(int(lag)): int(count) for lag, count in entry["alignment_lag_samples"].value_counts().items()
        }
        for measure in ST_MEASURES:
            entry[measure] = {
                "all": delta_statistics(group, measure),
                "mi": delta_statistics(group[group["label"] == 1], measure),
                "non_mi": delta_statistics(group[group["label"] == 0], measure),
                "by_lead": {
                    lead: {
                        key: value
                        for key, value in delta_statistics(lead_group, measure).items()
                        if key in ("n", "median_delta_mv", "median_abs_delta_mv", "p95_abs_delta_mv")
                    }
                    for lead, lead_group in group.groupby("lead", sort=False)
                },
            }
        summary[variant] = entry
    return summary


def run_st_analysis(layout: RunLayout, config: ProcessingConfig, n_per_class: int = 300, workers: int = 1) -> dict:
    if layout.subset != FULL:
        log("[st-analysis] uses the dataset-level label and split manifests; running on the full-dataset sample")
    records = select_records(layout, n_per_class)
    variants = filter_variants(config.filters)
    log(
        f"[st-analysis] {int((records['primary_mi_vs_rest_label'] == 1).sum())} MI + "
        f"{int((records['primary_mi_vs_rest_label'] == 0).sum())} non-MI training records; "
        f"reference {REFERENCE}; variants {[name for name in variants if name != REFERENCE]}"
    )
    tasks = [
        (str(layout.paths.raw_dir), row.filename_lr, int(row.ecg_id), int(row.primary_mi_vs_rest_label), config)
        for row in records.itertuples(index=False)
    ]
    outputs = map_tasks(analyse_record, tasks, workers, "st-analysis", report_every=100)
    statuses = pd.Series([output["status"] for output in outputs]).value_counts().to_dict()
    table = pd.DataFrame([row for output in outputs for row in output["rows"]])
    table = table.sort_values(["variant", "ecg_id", "lead"]).reset_index(drop=True)
    analysed = {output["ecg_id"] for output in outputs if output["status"] == "ok"}
    labels = records.set_index("ecg_id")["primary_mi_vs_rest_label"]

    out_dir = layout.reports_dir / "st_filter_analysis"
    written = write_table(table, out_dir / "st_filter_records", csv=False)
    report = {
        "generated_at": utc_now(),
        "question": "Change in ST-J0/ST-J60 (mV, PR-baseline referenced) caused by each high-pass filter variant",
        "protocol": {
            "partition": "train (primary cohort)",
            "validation_or_test_used": False,
            "random_seed": GLOBAL_RANDOM_SEED,
            "n_per_class_requested": n_per_class,
            "reference": REFERENCE,
            "delineation": "QRS onset/offset from the reference templates, shared by all variants",
            "r_peaks": "pipeline consensus peaks (identical beats for every variant)",
            "causal_alignment": "templates aligned to the reference by cross-correlation (lag recorded)",
            "category_threshold_mv": ST_CATEGORY_MV,
        },
        "filters": {name: dataclasses.asdict(filters) for name, filters in variants.items()},
        "records": {
            "selected": int(len(records)),
            "selected_mi": int((records["primary_mi_vs_rest_label"] == 1).sum()),
            "analysed": len(analysed),
            "analysed_mi": int(sum(int(labels[ecg_id]) == 1 for ecg_id in analysed)),
            "status_counts": {str(key): int(value) for key, value in statuses.items()},
        },
        "variants": summarise(table),
        "outputs": [relative_to_project(path) for path in written],
    }
    write_json(out_dir / "st_filter_analysis.json", report)
    if layout.subset == FULL:
        write_json(layout.metrics_dir() / "st_filter_analysis.json", report)
    for name, entry in report["variants"].items():
        j0, j60 = entry["st_j0"]["all"], entry["st_j60"]["all"]
        if j60.get("n"):
            log(
                f"[st-analysis] {name:<30} J0 median|d|={j0['median_abs_delta_mv']:.4f} "
                f"p95={j0['p95_abs_delta_mv']:.4f} | J60 bias={j60['median_delta_mv']:+.4f} "
                f"median|d|={j60['median_abs_delta_mv']:.4f} p95={j60['p95_abs_delta_mv']:.4f} "
                f">0.05mV={j60['fraction_abs_delta_gt_0.05_mv']:.3f} "
                f"category change={j60['category_change_fraction']:.3f}"
            )
    return report
