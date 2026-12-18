"""Phase 2/3 research summaries built from the processed outputs; no number in them is typed in by hand.

Writes four JSON summaries to the metrics directory, inspection tables and a Markdown research summary.
No classification metric is reported because no model is trained before Phase 4.
"""

from __future__ import annotations

import os
from dataclasses import asdict

import numpy as np
import pandas as pd

from ml_engine.config import PTBXL_LEADS, ProcessingConfig
from ml_engine.features.registry import PATHWAY_B, PATHWAYS
from ml_engine.pipeline.assemble import ML_READY_FILES, column_roles, quality_exclusions_by_class
from ml_engine.pipeline.io import (
    git_commit,
    git_dirty,
    read_json,
    relative_to_project,
    utc_now,
    write_csv,
    write_json,
)
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import log

NOT_REPORTED = (
    "No classification performance (accuracy, ROC-AUC, ...) is reported: no model is trained before Phase 4. "
    "MI labels are PTB-XL diagnostic annotations, not adjudicated clinical outcomes."
)
CLASSES = {1: "mi", 0: "non_mi"}
PARTITIONS = ("train", "validation", "test")
SUMMARY_FILES = {
    "dataset": "phase2_dataset_summary.json",
    "features": "phase3_feature_summary.json",
    "quality": "signal_quality_summary.json",
    "performance": "processing_performance.json",
}


def _header(layout: RunLayout) -> dict:
    return {"generated_at": utc_now(), "subset": layout.subset, "git_commit": git_commit(), "git_dirty": git_dirty(),
            "scope": NOT_REPORTED}  # fmt: skip


def _class_counts(frame: pd.DataFrame, label: str) -> dict:
    positive, total = int(frame[label].eq(1).sum()), len(frame)
    return {"records": total, "patients": int(frame["patient_id"].nunique()), "mi": positive,
            "non_mi": total - positive, "mi_fraction": round(positive / total, 4) if total else None}  # fmt: skip


def _describe(values: pd.Series) -> dict:
    v = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if v.size == 0:
        return {"n": 0}
    q = np.percentile(v, [0, 25, 50, 75, 100])
    quartiles = dict(zip(("min", "q1", "median", "q3", "max"), (float(x) for x in q), strict=True))
    return {"n": int(v.size), "mean": round(float(v.mean()), 2), "sd": round(float(v.std(ddof=1)), 2), **quartiles}


def dataset_summary(layout: RunLayout) -> dict:
    validation = read_json(layout.validation_dir / "dataset_validation.json")
    labels = read_json(layout.labels_dir / "label_mapping_report.json")
    splits = read_json(layout.splits_dir / "split_summary.json")
    manifest = pd.read_parquet(layout.labels_dir / "label_manifest.parquet")
    exclusions = pd.read_parquet(layout.exclusions_dir / "exclusion_manifest.parquet")
    split_manifest = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")
    primary = manifest[manifest["in_primary_mi_vs_rest"].astype(bool)].merge(
        split_manifest[["ecg_id", "partition"]], on="ecg_id", validate="one_to_one"
    )
    per_patient = manifest.groupby("patient_id").size()
    annotations = [c for c in manifest.columns if c.startswith("ann_")]
    demographics = {
        "age_years_all_records": _describe(manifest["age_years"]),
        "age_censored_at_90_records": int(manifest["age_censored"].sum()),
        "age_implausible_records": int(manifest["age_implausible"].sum()),
        "age_years_primary_by_class": {
            CLASSES[c]: _describe(primary.loc[primary["primary_mi_vs_rest_label"].eq(c), "age_years"]) for c in CLASSES
        },
        "sex_records": manifest["sex"].value_counts(dropna=False).to_dict(),
        "sex_patients": manifest.drop_duplicates("patient_id")["sex"].value_counts(dropna=False).to_dict(),
        "sex_primary_by_class": {
            CLASSES[c]: primary.loc[primary["primary_mi_vs_rest_label"].eq(c), "sex"].value_counts().to_dict()
            for c in CLASSES
        },
        "height_cm_available": int(manifest["height_cm"].notna().sum()),
        "weight_kg_available": int(manifest["weight_kg"].notna().sum()),
        "cleaning_rules": "age code 300 = 90+ years (censored); height outside 50-250 cm and weight outside 2-300 kg "
        "set to missing; age < 18 excluded from both cohorts (adult target population)",
    }
    return {
        **_header(layout),
        "dataset": validation["dataset"],
        "validation": {k: validation[k] for k in validation if k not in ("generated_at", "dataset", "folds")},
        "acquisition": {
            "devices": int(manifest["device"].nunique()),
            "sites": int(manifest["site"].nunique()),
            "validated_by_human_fraction": round(float(manifest["validated_by_human"].mean()), 4),
        },
        "labels": {k: labels[k] for k in labels if k != "cohorts_before_signal_quality"},
        "cohorts_before_signal_quality": labels["cohorts_before_signal_quality"],
        "exclusions_by_pathway_cohort_stage_reason": {
            f"{p}|{c}|{s}|{r}": int(n)
            for (p, c, s, r), n in exclusions.groupby(["pathway", "cohort", "stage", "reason_code"]).size().items()
        },
        "primary_cohort_by_partition": {
            part: _class_counts(primary[primary["partition"].eq(part)], "primary_mi_vs_rest_label")
            for part in PARTITIONS
        },
        "partitions": splits["partitions"],
        "partition_scheme": splits["scheme"],
        "patient_separation": splits["patient_separation"],
        "folds": validation["folds"],
        "recordings_per_patient": {
            "patients": int(per_patient.size),
            "distribution": {str(k): int(v) for k, v in per_patient.value_counts().sort_index().items()},
            "patients_with_multiple_records": int((per_patient > 1).sum()),
            "records_from_patients_with_multiple_records": int(per_patient[per_patient > 1].sum()),
        },
        "demographics": demographics,
        "quality_annotations_records": {c.removeprefix("ann_"): int(manifest[c].sum()) for c in annotations},
    }


def _missingness(layout: RunLayout, pathway: str) -> dict:
    frame = pd.read_parquet(layout.reports_dir / f"missingness_train_{ML_READY_FILES[pathway]}.parquet")
    frame = frame.set_index("feature_name")
    gap = (frame["missing_fraction_train_mi"] - frame["missing_fraction_train_non_mi"]).sort_values(ascending=False)
    top = frame["missing_fraction_train"].sort_values(ascending=False).head(8)
    return {
        "features_with_missing_values_train": int((frame["missing_fraction_train"] > 0).sum()),
        "max_missing_fraction_train": round(float(frame["missing_fraction_train"].max()), 4),
        "top_missing_train": {k: round(float(v), 4) for k, v in top.items()},
        "largest_mi_minus_non_mi_missing_gap": {
            k: {
                "mi": round(float(frame.loc[k, "missing_fraction_train_mi"]), 4),
                "non_mi": round(float(frame.loc[k, "missing_fraction_train_non_mi"]), 4),
            }
            for k in gap.head(5).index
        },  # fmt: skip
    }


def feature_summary(layout: RunLayout) -> dict:
    metadata = read_json(layout.metadata_dir / "processing_metadata.json")
    qa = read_json(layout.reports_dir / "feature_validation_report.json")
    dictionary = pd.read_parquet(layout.metadata_dir / "feature_dictionary.parquet")
    processed = metadata["record_counts"]["processed"]
    failures = metadata["record_counts"]["processing_failures"]
    pathways: dict = {}
    for pathway in PATHWAYS:
        table = pd.read_parquet(layout.ml_ready_dir / f"{ML_READY_FILES[pathway]}.parquet")
        roles = column_roles(pathway)
        features = roles["feature"]
        spec = dictionary[dictionary["pathway"].eq(pathway)]
        available = table[features].notna()
        report = qa["pathways"][pathway]
        pathways[pathway] = {
            "feature_count": len(features),
            "features_by_group": spec["group"].value_counts().to_dict(),
            "features_by_stage": spec["extraction_stage"].value_counts().to_dict(),
            "features_by_unit": spec["unit"].value_counts().to_dict(),
            "non_feature_columns": {k: v for k, v in roles.items() if k != "feature"},
            "ml_ready_rows": len(table),
            "ml_ready_patients": int(table["patient_id"].nunique()),
            "feature_cells_available_fraction": round(float(available.to_numpy().mean()), 4),
            "records_with_all_features": int(available.all(axis=1).sum()),
            "feature_available_fraction_min": round(float(available.mean().min()), 4),
            "training_missingness": _missingness(layout, pathway),
            "quality_assurance": {
                **{k: report[k] for k in ("status", "n_checks", "n_pass", "n_warn", "n_fail")},
                "warnings": [c for c in report["checks"] if c["status"] != "pass"],
                "training_reports": report["training_reports"],
            },
        }
    return {
        **_header(layout),
        "versions": {
            k: metadata[k]
            for k in (
                "pipeline_version",
                "feature_extraction_version",
                "schema_version",
                "signal_quality_method",
                "processing_config_hash",
                "random_seed",
            )
        },  # fmt: skip
        "extraction": {
            "records_processed": processed,
            "records_with_processing_failure": failures,
            "record_success_rate": round((processed - failures) / processed, 6) if processed else None,
            "stages_complete": {s: v["complete"] for s, v in metadata["stages"].items()},
            "warnings_total": sum(v["warnings_total"] for v in metadata["stages"].values()),
        },
        "pathways": pathways,
        "feature_qa_status": qa["status"],
        "method_validation_files": [
            str(relative_to_project(layout.metrics_dir() / name))
            for name in (
                "rpeak_polarity_evaluation.json",
                "delineation_validation_summary.json",
                "st_filter_analysis.json",
            )  # fmt: skip
            if (layout.metrics_dir() / name).exists()
        ],
    }


def quality_summary(layout: RunLayout, config: ProcessingConfig) -> dict:
    quality = pd.read_parquet(layout.quality_dir / "signal_quality_report.parquet")
    labels = pd.read_parquet(layout.splits_dir / "split_manifest.parquet")
    frame = quality.merge(labels[["ecg_id", "partition", "in_primary_mi_vs_rest", "primary_mi_vs_rest_label"]],
                          on="ecg_id", validate="one_to_one")  # fmt: skip
    primary = frame[frame["in_primary_mi_vs_rest"].astype(bool)]
    train = primary[primary["partition"].eq("train")]
    lead_b = config.features.single_lead.upper()

    def flags(rows: pd.DataFrame, lead: str) -> dict:
        exploded = rows[f"sqi__{lead}__flags"].fillna("").str.split("|").explode()
        counts = exploded[exploded.ne("")].value_counts()
        return {k: round(100 * int(v) / len(rows), 2) for k, v in counts.items()} if len(rows) else {}

    def classes(rows: pd.DataFrame, column: str) -> dict:
        return {k: int(v) for k, v in rows[column].value_counts().items()}

    exclusions = pd.read_parquet(layout.exclusions_dir / "exclusion_manifest.parquet")
    signal_stage = exclusions[exclusions["stage"].isin(["signal_quality", "feature_extraction"])]
    inverted = quality["sqi_record__detection_inverted_leads"].fillna("").str.split("|").explode()
    hf = quality[[f"sqi__{lead}__hf_ratio" for lead in PTBXL_LEADS]].to_numpy(dtype=float)
    return {
        **_header(layout),
        "method": str(quality["sqi_method"].iloc[0]),
        "thresholds": asdict(config.quality),
        "records": len(quality),
        "record_class_all_records": {
            "A_multilead": classes(quality, "sqi_record__A_class"),
            "B_single_lead": classes(quality, "sqi_record__B_class"),
        },  # fmt: skip
        "record_class_train_primary_by_label": {
            CLASSES[c]: {
                "A_multilead": classes(train[train["primary_mi_vs_rest_label"].eq(c)], "sqi_record__A_class"),
                "B_single_lead": classes(train[train["primary_mi_vs_rest_label"].eq(c)], "sqi_record__B_class"),
            }
            for c in CLASSES
        },  # fmt: skip
        "lead_class_all_records": {lead: classes(quality, f"sqi__{lead}__class") for lead in PTBXL_LEADS},
        "lead_flag_pct_all_records": {lead: flags(quality, lead) for lead in PTBXL_LEADS},
        "single_lead": lead_b,
        "single_lead_flag_pct_train_primary_by_label": {
            CLASSES[c]: flags(train[train["primary_mi_vs_rest_label"].eq(c)], lead_b) for c in CLASSES
        },
        "lead_hard_failures": {
            lead: {
                k: int(v)
                for k, v in quality[f"sqi__{lead}__failures"]
                .fillna("")
                .str.split("|")
                .explode()
                .loc[lambda s: s.ne("")]
                .value_counts()
                .items()
            }
            for lead in PTBXL_LEADS
        },  # fmt: skip
        "detection_on_inverted_signal_records_by_lead": {
            k: int(v) for k, v in inverted[inverted.ne("")].value_counts().items()
        },  # fmt: skip
        "consensus_beats": _describe(quality["sqi_record__consensus_beats"]),
        "hf_ratio_all_leads": {
            "max": float(np.nanmax(hf)),
            "p99": float(np.nanpercentile(hf, 99)),
            "threshold": config.quality.hf_ratio_max,
            "lead_recordings": int(np.isfinite(hf).sum()),
            "lead_recordings_above_threshold": int((hf > config.quality.hf_ratio_max).sum()),
        },  # fmt: skip
        "signal_stage_exclusions": {
            "records": int(signal_stage.shape[0]),
            "by_pathway_cohort": quality_exclusions_by_class(exclusions),
        },  # fmt: skip
        "policy": "Only an unusable signal (pathway A: at least "
        f"{config.quality.unusable_leads_for_record_exclusion} leads with hard failures such as missing samples, flat "
        "line or saturation; pathway B: the single lead unusable) or a processing failure excludes a record. Soft "
        "classes (good / acceptable / poor) and flags never exclude records; they are carried as context, and a hard "
        "lead failure sets that lead's features to missing. Quality is not abnormality: several soft flags are more "
        "frequent in MI-annotated records (single_lead_flag_pct_train_primary_by_label), so filtering on them would "
        "risk selection bias.",
    }


def performance_summary(layout: RunLayout) -> dict:
    metadata = read_json(layout.metadata_dir / "processing_metadata.json")
    stages = {}
    for name, stage in metadata["stages"].items():
        wall = sum(run["wall_seconds"] for run in stage["runs"])
        stages[name] = {
            "wall_seconds": round(wall, 1),
            "runs": len(stage["runs"]),
            "workers": sorted({run["workers"] for run in stage["runs"]}),
            "records": stage["records_done"],
            "records_per_second": round(stage["records_done"] / wall, 1) if wall else None,
            "worker_seconds_total": stage["worker_seconds_total"],
            "record_seconds_mean": stage["record_seconds_mean"],
            "record_seconds_max": stage["record_seconds_max"],
            "chunks": stage["n_chunks"],
        }
    figures = {}
    for phase in ("phase2", "phase3"):
        manifest_path = layout.figures_dir(phase) / "figure_manifest.json"
        if manifest_path.exists():
            manifest = read_json(manifest_path)
            figures[phase] = {"figures": manifest["figure_count"], "seconds": manifest["seconds"]}
    return {
        **_header(layout),
        "machine": {**metadata["environment"], "logical_cpus": os.cpu_count()},
        "feature_extraction_stages": stages,
        "feature_extraction_wall_seconds": round(sum(s["wall_seconds"] for s in stages.values()), 1),
        "figure_generation": figures,
        "notes": "Wall-clock times of the most recent complete run of each cached stage on the machine above; "
        "rerunning a complete stage reuses the cache and takes seconds.",
    }


def run_report(layout: RunLayout, config: ProcessingConfig) -> dict:
    from ml_engine.pipeline.report_markdown import render_summary

    summaries = {
        "dataset": dataset_summary(layout),
        "features": feature_summary(layout),
        "quality": quality_summary(layout, config),
        "performance": performance_summary(layout),
    }
    for key, payload in summaries.items():
        write_json(layout.metrics_dir() / SUMMARY_FILES[key], payload)
        log(f"[summary] wrote {relative_to_project(layout.metrics_dir() / SUMMARY_FILES[key])}")
    tables_dir = layout.metrics_dir().parent / "tables"
    dictionary = pd.read_csv(layout.metadata_dir / "feature_dictionary.csv")
    write_csv(dictionary, tables_dir / "phase3_feature_dictionary.csv")
    rows = [
        {"partition": part, **counts} for part, counts in summaries["dataset"]["primary_cohort_by_partition"].items()
    ]
    write_csv(pd.DataFrame(rows), tables_dir / "phase2_primary_cohort_by_partition.csv")
    path = render_summary(layout, config, summaries)
    log(f"[summary] wrote {relative_to_project(path)} ({PATHWAY_B} lead {config.features.single_lead})")
    return summaries
