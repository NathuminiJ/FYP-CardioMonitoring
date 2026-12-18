"""Generate the Phase 4 results report from the frozen metrics and figure files."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ml_engine.config import PROJECT_ROOT, DataPaths
from ml_engine.models.pipelines import FAMILIES
from ml_engine.pipeline.io import read_json, sha256_file

FIGURE_TITLES = {
    "fig01_clinical_model_comparison.png": "Clinical pathway model comparison",
    "fig02_wearable_model_comparison.png": "Wearable pathway model comparison",
    "fig03_A_roc.png": "Clinical ROC curves",
    "fig04_B_roc.png": "Wearable ROC curves",
    "fig05_A_pr.png": "Clinical precision-recall curves",
    "fig06_B_pr.png": "Wearable precision-recall curves",
    "fig07_confusion_matrices.png": "Confusion matrices for all eight configurations",
    "fig08_sensitivity_specificity.png": "Sensitivity versus specificity",
    "fig09_validation_thresholds.png": "Validation threshold curves",
    "fig10_training_validation.png": "Training CV and validation performance",
    "fig11_reliability.png": "Calibration reliability diagrams",
    "fig12_latency.png": "Model inference latency",
    "fig13_duration.png": "Model training duration",
    "fig14_pathway_comparison.png": "Clinical versus wearable comparison",
    "fig15_confidence_intervals.png": "Key metric confidence intervals",
    "fig16_mlp_convergence.png": "MLP convergence",
}


def experiment_dir(experiment_id: str) -> Path:
    return DataPaths.resolve().results_dir / "experiments" / experiment_id


def metrics_dir() -> Path:
    return DataPaths.resolve().results_dir / "metrics" / "phase4"


def fmt(value, digits: int = 4) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines.extend("| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |" for row in rows)
    return "\n".join(lines)


def section_table(title: str, frame: pd.DataFrame, columns: list[str], digits: int = 4) -> list[str]:
    available = [column for column in columns if column in frame.columns]
    rows = [[fmt(value, digits) for value in row] for row in frame[available].itertuples(index=False, name=None)]
    return [f"### {title}", "", markdown_table(available, rows), ""]


def render(experiment_id: str, output: Path | None = None) -> Path:
    root = experiment_dir(experiment_id)
    metric_root = metrics_dir()
    manifest = read_json(root / "experiment_manifest.json")
    authorization = manifest["training_authorization"]
    tables: dict[str, pd.DataFrame] = {}
    for name in (
        "heldout_test_results",
        "cross_validation_results",
        "validation_results",
        "calibration_results",
        "confidence_intervals",
        "paired_comparisons",
        "subgroup_analysis",
        "error_analysis",
    ):
        table = pd.read_csv(metric_root / f"{name}.csv")
        if "experiment_id" in table.columns:
            table = table.loc[table["experiment_id"] == experiment_id].copy()
        tables[name] = table
    heldout = tables["heldout_test_results"]
    cross_validation = tables["cross_validation_results"]
    validation = tables["validation_results"]
    calibration = tables["calibration_results"]
    intervals = tables["confidence_intervals"]
    paired = tables["paired_comparisons"]
    subgroups = tables["subgroup_analysis"]
    errors = tables["error_analysis"]
    registry = read_json(metric_root / "model_registry.json")["models"]
    benchmark = read_json(metric_root / "inference_benchmark.json")["models"]
    training = read_json(metric_root / "training_performance.json")["models"]
    confusion = read_json(metric_root / "confusion_matrices.json")["matrices"]

    preferred = manifest["model_selection"]["preferred"]
    clinical = preferred["A_multilead"]
    wearable = preferred["B_single_lead"]
    target_rows = heldout[heldout["model_family"].isin(("logistic_regression", "random_forest", "xgboost", "mlp"))]
    recall_hits = int((target_rows["recall"] >= 0.85).sum())
    auc_hits = int((target_rows["roc_auc"] >= 0.85).sum())
    paired_significant = int(paired["significant_by_ci"].sum()) if not paired.empty else 0

    lines = [
        "# Phase 4 research results",
        "",
        f"Experiment: `{experiment_id}`  ",
        f"Generated: {manifest['frozen_at']}  ",
        f"Git commit at freeze: `{manifest.get('git_commit')}`  ",
        f"Manifest SHA-256: `{sha256_file(root / 'experiment_manifest.json')}`",
        "",
        "> **Research boundary.** PTB-XL MI classification is a retrospective research proxy for ECG-based",
        "> assessment. These scores do not predict post-discharge ACS deterioration, readmission or mortality.",
        "> Pathway B is a single-lead technical feasibility study, not a clinically validated wearable diagnostic.",
        "",
        "## 1. Readiness and authorisation",
        "",
        f"- Readiness gate: **{manifest['readiness_gate']['result']}** "
        f"(evidence: `{manifest['readiness_gate']['evidence']}`).",
        f"- Training authorised at: {authorization['authorised_at']} by {authorization['authorised_by']}.",
        f"- Authorisation scope: {authorization['scope']}.",
        f"- Execution profile: `{manifest['execution_profile']['name']}` with "
        f"{manifest['execution_profile']['search_iterations']} search iterations, "
        f"{manifest['execution_profile']['cv_splits']} grouped-CV splits and "
        f"{manifest['execution_profile']['bootstrap_repetitions']} bootstrap repetitions.",
        f"- Frozen before fold 10 access: "
        f"**{'yes' if manifest['model_selection']['selected_before_fold_10_access'] else 'no'}**.",
        "",
        "## 2. Dataset and partitions",
        "",
        markdown_table(
            ["Item", "Value"],
            [
                [
                    "Dataset",
                    f"PTB-XL {manifest['dataset']['dataset_version']}, "
                    f"processed {manifest['dataset']['processed_version']}",
                ],
                ["Cohort", manifest["dataset"]["cohort"]],
                ["Label", manifest["dataset"]["label"]],
                ["Training folds", ", ".join(str(value) for value in manifest["dataset"]["partitions"]["train"])],
                ["Validation fold", ", ".join(str(value) for value in manifest["dataset"]["partitions"]["validation"])],
                ["Held-out fold", ", ".join(str(value) for value in manifest["dataset"]["partitions"]["test"])],
                ["Pathway A features", str(manifest["feature_schemas"]["A_multilead"]["feature_count"])],
                ["Pathway B features", str(manifest["feature_schemas"]["B_single_lead"]["feature_count"])],
            ],
        ),
        "",
        "The Phase 2–3 gate reproduced 21,799 source records, 19,920 eligible primary-cohort records, 17,531 unique",
        "patients, 4,132 MI and 15,788 non-MI records, with 15,901 / 2,009 / 2,010 train / validation / test records",
        "and zero patients spanning partitions. Full provenance is in",
        "`documentation/evidence/opencode-handover-audit.md`.",
        "",
        "## 3. Methodology",
        "",
        f"- Model families: {', '.join(FAMILIES[:4])}.",
        f"- Cross-validation: {manifest['protocol']['cv']['scheme']}; patient grouping is verified at runtime.",
        f"- Preprocessing: {manifest['preprocessing']['transformers']}.",
        f"- Threshold rule: {manifest['model_selection']['threshold_rule']}",
        f"- Selection rule: {manifest['model_selection']['rule']}",
        f"- Confidence intervals: {manifest['confidence_interval_method']}.",
        "- MLP early stopping is disabled because scikit-learn's internal split can separate recordings from one",
        "  patient.",
        "- SMOTE is restricted to the linear reference model; tree and MLP searches compare only real-record",
        "  strategies because interpolating physiological ECG features can create implausible combinations.",
        "",
        "## 4. Cross-validation results",
        "",
        *section_table(
            "Grouped-CV performance",
            cross_validation,
            ["pathway", "model_family", "roc_auc", "average_precision", "recall", "specificity", "f1"],
        ),
        "## 5. Validation results and frozen thresholds",
        "",
        *section_table(
            "Validation performance",
            validation,
            ["pathway", "model_family", "roc_auc", "average_precision", "recall", "specificity", "f1"],
        ),
        *section_table(
            "Selected thresholds",
            pd.DataFrame(
                [
                    {
                        "model_id": mid,
                        "pathway": manifest["models"][mid]["pathway"],
                        "family": manifest["models"][mid]["model_family"],
                        "threshold": manifest["models"][mid]["threshold"],
                        "calibration": (
                            manifest["models"][mid]["calibration"].get("method", "none")
                            if isinstance(manifest["models"][mid]["calibration"], dict)
                            else manifest["models"][mid]["calibration"]
                        ),
                    }
                    for mid in manifest["models"]
                ]
            ),
            ["model_id", "pathway", "family", "threshold", "calibration"],
        ),
        "## 6. Held-out test performance",
        "",
        *section_table(
            "All frozen models on fold 10",
            heldout,
            [
                "pathway",
                "model_family",
                "accuracy",
                "precision",
                "recall",
                "specificity",
                "f1",
                "roc_auc",
                "average_precision",
                "pr_auc",
                "brier",
                "tp",
                "tn",
                "fp",
                "fn",
                "threshold",
            ],
        ),
        f"Primary configurations meeting the recall target: **{recall_hits}/{len(target_rows)}**. "
        f"Primary configurations meeting the ROC-AUC target: **{auc_hits}/{len(target_rows)}**.",
        "",
        "## 7. Calibration and uncertainty",
        "",
        *section_table(
            "Calibration diagnostics",
            calibration,
            ["model_id", "brier", "ece", "calibration_intercept", "calibration_slope"],
        ),
        *section_table(
            "Patient-clustered bootstrap intervals",
            intervals[intervals["model_id"].str.contains("__logistic|__random|__xgboost|__mlp")],
            ["model_id", "metric", "point", "ci_low", "ci_high", "n_boot", "n_valid"],
        ),
        f"Paired patient-clustered comparisons with intervals excluding zero: **{paired_significant}/{len(paired)}** "
        "reported model/metric combinations; small point-estimate differences are not treated as superiority.",
        "",
        *section_table(
            "Selected paired comparisons",
            paired[paired["metric"].isin(("roc_auc", "recall", "specificity"))],
            ["pathway", "model_a", "model_b", "metric", "difference", "ci_low", "ci_high", "significant_by_ci"],
        ),
        "## 7a. Descriptive subgroups",
        "",
        *section_table(
            "Held-out subgroup estimates",
            subgroups[subgroups["status"] == "estimated"],
            [
                "model_id",
                "subgroup",
                "level",
                "n",
                "roc_auc",
                "recall",
                "specificity",
                "roc_auc_ci_low",
                "roc_auc_ci_high",
            ],
        ),
        f"Subgroup rows with insufficient samples: **{int((subgroups['status'] == 'insufficient_sample').sum())}**; "
        f"single-class rows where uncertainty is undefined: "
        f"**{int((subgroups['status'] == 'single_class_uncertainty_undefined').sum())}**.",
        "",
        "## 8. Confusion matrices",
        "",
        *[
            f"- `{mid}` ({spec['pathway']} / {spec['model_family']}, threshold {fmt(spec['threshold'], 3)}): "
            f"TN={matrix['matrix'][0][0]}, FP={matrix['matrix'][0][1]}, "
            f"FN={matrix['matrix'][1][0]}, TP={matrix['matrix'][1][1]}."
            for mid, matrix in confusion.items()
            for spec in [manifest["models"][mid]]
        ],
        "",
        "## 9. Preferred models",
        "",
        markdown_table(
            [
                "Role",
                "Model",
                "Validation ROC-AUC",
                "Validation recall",
                "Validation specificity",
                "Target met",
                "Fallback",
            ],
            [
                [
                    "Clinical multi-lead",
                    clinical["model_id"],
                    fmt(clinical["validation_metrics"]["roc_auc"]),
                    fmt(clinical["validation_metrics"]["recall"]),
                    fmt(clinical["validation_metrics"]["specificity"]),
                    str(clinical["recall_target_met"]),
                    str(clinical["fallback_used"]),
                ],
                [
                    "Wearable-compatible single-lead",
                    wearable["model_id"],
                    fmt(wearable["validation_metrics"]["roc_auc"]),
                    fmt(wearable["validation_metrics"]["recall"]),
                    fmt(wearable["validation_metrics"]["specificity"]),
                    str(wearable["recall_target_met"]),
                    str(wearable["fallback_used"]),
                ],
            ],
        ),
        "",
        f"The deployment wearable model is from Pathway B only: `{wearable['model_id']}`.",
        "",
        "## 10. Computational performance",
        "",
        markdown_table(
            ["Model", "Training s", "Loading ms", "Single-record ms", "P95 ms", "Batch ms/record", "Artifact bytes"],
            [
                [
                    mid,
                    fmt(training.get(mid)),
                    fmt(item["model_loading_ms"], 2),
                    fmt(item["single_record_median_ms"], 3),
                    fmt(item["single_record_p95_ms"], 3),
                    fmt(item["batch_per_record_ms"], 3),
                    str(item["artifact_size_bytes"]),
                ]
                for mid, item in sorted(benchmark.items())
            ],
        ),
        "",
        "These are model-only local timings; the three-second end-to-end alert target requires system integration and",
        "is not evaluated here.",
        "",
        "## 11. Error analysis and subgroups",
        "",
        f"- Descriptive error-analysis rows: {len(errors)}; subgroup-analysis rows: {len(subgroups)}.",
        "- Analyses are descriptive and were not used to retune frozen models or thresholds.",
        "- No diagnostic subgroup field was used as a predictive input.",
        "- MI territory information is not available as a separate field in the frozen feature tables; this is",
        "  as a limitation rather than inferred from diagnostic codes.",
        "",
        *section_table(
            "Held-out false-negative/positive counts by subgroup",
            errors[errors["subgroup"] != "overall"],
            ["model_id", "pathway", "error", "subgroup", "level", "count"],
        ),
        "## 12. Model artifacts",
        "",
        markdown_table(
            ["Model", "Artifact", "SHA-256 (first 16)", "Preferred"],
            [
                [item["model_id"], item["artifact_path"], item["artifact_sha256"][:16], str(item["preferred"])]
                for item in registry
            ],
        ),
        "",
        "Generated model binaries are intentionally excluded from Git. Reproduction commands are documented in",
        "`documentation/architecture/machine-learning-pipeline.md`.",
        "",
        "## 13. Research figures",
        "",
    ]
    figure_root = root / "figures"
    if not figure_root.exists():
        figure_root = DataPaths.resolve().figures_dir("phase4")
    available = {path.name for path in figure_root.glob("*.png")}
    figure_link = figure_root.relative_to(PROJECT_ROOT).as_posix()
    lines.extend(
        [f"- [{title}]({figure_link}/{name})" for name, title in FIGURE_TITLES.items() if name in available]
        or ["No figures are present yet; run `scripts/generate_phase4_figures.py`."]
    )
    lines += [
        "",
        "## 14. Limitations",
        "",
        "- MI labels are a research proxy; non-MI does not mean healthy.",
        "- Retrospective PTB-XL recordings are cleaner than ambulatory wearable signals; Pathway B performance is not",
        "  an estimate of real-world wearable diagnostic accuracy.",
        "- National Hospital Kandy data, ethics approval, clinical validation and usability evidence remain pending.",
        "- Calibration reflects this cohort and split; dataset shift in deployment is not quantified.",
        "- Some subgroup cells are too small for reliable estimates and are explicitly marked as such.",
        "- This is a bounded fast-profile search, not exhaustive optimisation; the extended profile is prepared for",
        "  the post-demonstration week.",
        "",
        "See `documentation/requirements/research-limitations.md` and `documentation/testing/phase4-testing-report.md`",
        "for the complete audit trail.",
        "",
    ]
    output = output or PROJECT_ROOT / "documentation" / "evidence" / "phase4-research-results.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    return output
