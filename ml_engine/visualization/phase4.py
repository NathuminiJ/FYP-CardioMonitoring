"""Publication-quality Phase 4 figures generated only from actual experiment outputs.

Every number plotted here is read from the frozen metrics, prediction tables or fitted artifacts. No illustrative or
hand-entered performance values are used. Each figure is written as 300 dpi PNG and SVG.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve, roc_curve

from ml_engine.config import DataPaths
from ml_engine.evaluation.metrics import POSITIVE_LABEL
from ml_engine.models.artifact import load_frozen_model
from ml_engine.pipeline.io import read_json

FAMILIES = ("logistic_regression", "random_forest", "xgboost", "mlp")
PATHWAY_LABELS = {"A_multilead": "Clinical multi-lead", "B_single_lead": "Wearable-compatible single-lead"}
COLOURS = {
    "logistic_regression": "#1f77b4",
    "random_forest": "#ff7f0e",
    "xgboost": "#2ca02c",
    "mlp": "#d62728",
    "dummy_majority": "#7f7f7f",
    "dummy_stratified": "#9467bd",
}
PRIMARY_METRICS = ("roc_auc", "recall", "specificity", "f1", "average_precision")


def experiment_dir(experiment_id: str) -> Path:
    return DataPaths.resolve().results_dir / "experiments" / experiment_id


def canonical_manifest(experiment_id: str) -> dict:
    """Read the exact manifest that was verified before fold-10 evaluation."""
    canonical = DataPaths.resolve().results_dir / "metrics" / "phase4" / "experiment_manifest.json"
    source = canonical if canonical.exists() else experiment_dir(experiment_id) / "experiment_manifest.json"
    return read_json(source)


def metrics_dir() -> Path:
    return DataPaths.resolve().results_dir / "metrics" / "phase4"


def figures_dir() -> Path:
    return DataPaths.resolve().figures_dir("phase4")


def setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 120,
            "savefig.dpi": 300,
            "font.size": 9,
            "axes.grid": True,
            "grid.alpha": 0.3,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.autolayout": True,
        }
    )


def save(fig: plt.Figure, name: str, output: Path) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    written = []
    for suffix in (".png", ".svg"):
        path = output / f"{name}{suffix}"
        fig.savefig(path, bbox_inches="tight")
        written.append(path)
    plt.close(fig)
    return written


def compare_table(experiment_id: str) -> pd.DataFrame:
    frame = pd.read_csv(metrics_dir() / "heldout_test_results.csv")
    return frame.loc[frame["experiment_id"] == experiment_id].copy()


def model_ids(manifest: dict, pathway: str) -> list[str]:
    return [
        mid
        for mid, spec in manifest["models"].items()
        if spec["pathway"] == pathway and spec["model_family"] in FAMILIES
    ]


def grouped_bar(frame: pd.DataFrame, output: Path, name: str, pathway: str, title: str) -> list[Path]:
    subset = frame.loc[(frame["pathway"] == pathway) & (frame["model_family"].isin(FAMILIES))]
    x = np.arange(len(PRIMARY_METRICS))
    width = 0.8 / len(subset)
    fig, axis = plt.subplots(figsize=(9, 4.6))
    for index, (_, row) in enumerate(subset.sort_values("model_family").iterrows()):
        values = [float(row[metric]) for metric in PRIMARY_METRICS]
        bars = axis.bar(
            x + index * width - 0.4 + width / 2,
            values,
            width,
            label=row["model_family"],
            color=COLOURS[row["model_family"]],
        )
        for bar, value in zip(bars, values, strict=True):
            axis.text(
                bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01, f"{value:.2f}", ha="center", fontsize=6.5
            )
    axis.set_xticks(x, [metric.replace("_", " ") for metric in PRIMARY_METRICS])
    axis.set_ylim(0, 1.08)
    axis.axhline(0.85, linestyle="--", color="black", linewidth=0.8, label="0.85 research target")
    axis.set_ylabel("Metric value (0-1)")
    axis.set_title(title)
    axis.legend(fontsize=7, ncol=3)
    return save(fig, name, output)


def curve_figure(experiment_id: str, manifest: dict, pathway: str, kind: str, output: Path) -> list[Path]:
    fig, axis = plt.subplots(figsize=(6.8, 5.6))
    for mid in model_ids(manifest, pathway):
        path = experiment_dir(experiment_id) / "predictions" / f"{mid}__test.parquet"
        table = pd.read_parquet(path)
        y = table["y_true"].to_numpy(dtype=int)
        score = table["score"].to_numpy(dtype=float)
        if kind == "roc":
            x_values, y_values, _ = roc_curve(y, score, pos_label=POSITIVE_LABEL)
            axis.plot(
                x_values,
                y_values,
                label=manifest["models"][mid]["model_family"],
                color=COLOURS[manifest["models"][mid]["model_family"]],
            )
        else:
            precision, recall, _ = precision_recall_curve(y, score, pos_label=POSITIVE_LABEL)
            axis.plot(
                recall,
                precision,
                label=manifest["models"][mid]["model_family"],
                color=COLOURS[manifest["models"][mid]["model_family"]],
            )
    if kind == "roc":
        axis.plot([0, 1], [0, 1], linestyle="--", color="grey", linewidth=0.8, label="chance")
        axis.set_xlabel("False-positive rate")
        axis.set_ylabel("True-positive rate (sensitivity)")
        axis.set_title(f"{PATHWAY_LABELS[pathway]}: held-out ROC curves")
    else:
        axis.set_xlabel("Recall (sensitivity)")
        axis.set_ylabel("Precision")
        axis.set_title(f"{PATHWAY_LABELS[pathway]}: held-out precision-recall curves")
    axis.legend(fontsize=8)
    suffix = "roc" if kind == "roc" else "pr"
    numbers = {
        ("A_multilead", "roc"): "03",
        ("B_single_lead", "roc"): "04",
        ("A_multilead", "pr"): "05",
        ("B_single_lead", "pr"): "06",
    }
    return save(fig, f"fig{numbers[(pathway, kind)]}_{pathway.split('_')[0]}_{suffix}", output)


def confusion_figure(output: Path) -> list[Path]:
    data = read_json(metrics_dir() / "confusion_matrices.json")["matrices"]
    fig, axes = plt.subplots(2, 4, figsize=(12, 6.4))
    for row_index, pathway in enumerate(("A_multilead", "B_single_lead")):
        for column_index, family in enumerate(FAMILIES):
            axis = axes[row_index, column_index]
            entry = next(
                item for item in data.values() if item["pathway"] == pathway and item["model_family"] == family
            )
            matrix = np.asarray(entry["matrix"], dtype=int)
            image = axis.imshow(matrix, cmap="Blues", vmin=0, vmax=matrix.max())
            for i in range(2):
                for j in range(2):
                    axis.text(j, i, f"{matrix[i, j]:,}", ha="center", va="center", fontsize=9)
            axis.set_xticks([0, 1], ["Pred -", "Pred +"])
            axis.set_yticks([0, 1], ["True -", "True +"])
            axis.set_title(family.replace("_", "\n"), fontsize=8)
            image.set_clim(0, matrix.max())
    fig.suptitle("Held-out confusion matrices (frozen thresholds)")
    fig.colorbar(image, ax=axes.ravel().tolist(), shrink=0.8)
    return save(fig, "fig07_confusion_matrices", output)


def sensitivity_specificity_figure(frame: pd.DataFrame, output: Path) -> list[Path]:
    subset = frame[frame["model_family"].isin(FAMILIES)]
    fig, axis = plt.subplots(figsize=(7.2, 5.4))
    for pathway, marker in (("A_multilead", "o"), ("B_single_lead", "s")):
        rows = subset[subset["pathway"] == pathway]
        axis.scatter(rows["specificity"], rows["recall"], marker=marker, s=90, label=PATHWAY_LABELS[pathway])
        for _, row in rows.iterrows():
            axis.annotate(row["model_family"].replace("_", " "), (row["specificity"], row["recall"]), fontsize=6.5)
    axis.axhline(0.85, linestyle="--", color="black", linewidth=0.8, label="recall target 0.85")
    axis.set_xlabel("Specificity")
    axis.set_ylabel("Sensitivity (recall)")
    axis.set_title("Held-out sensitivity-specificity trade-off")
    axis.legend(fontsize=8)
    return save(fig, "fig08_sensitivity_specificity", output)


def threshold_figure(experiment_id: str, output: Path) -> list[Path]:
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    curves = sorted((experiment_dir(experiment_id) / "threshold_curves").glob("*.json"))
    for axis, pathway in zip(axes, ("A_multilead", "B_single_lead"), strict=True):
        for path in curves:
            if not path.name.startswith(pathway):
                continue
            data = read_json(path)
            family = path.stem.split("__")[1]
            if family not in FAMILIES:
                continue
            threshold = np.asarray(data["threshold"], dtype=float)
            axis.plot(
                threshold, data["recall"], label=f"{family} recall", color=COLOURS[family], linestyle="-", linewidth=1
            )
            axis.plot(
                threshold,
                data["specificity"],
                label=f"{family} specificity",
                color=COLOURS[family],
                linestyle="--",
                linewidth=1,
            )
        axis.axhline(0.85, linestyle=":", color="black", linewidth=0.8)
        axis.set_xlabel("Classification threshold")
        axis.set_title(PATHWAY_LABELS[pathway])
    axes[0].set_ylabel("Recall / specificity")
    axes[0].legend(fontsize=5.5, ncol=2)
    fig.suptitle("Validation-fold threshold trade-off (fold 9; no test data)")
    return save(fig, "fig09_validation_thresholds", output)


def training_comparison_figure(experiment_id: str, output: Path) -> list[Path]:
    cv = pd.read_csv(metrics_dir() / "cross_validation_results.csv")
    validation = pd.read_csv(metrics_dir() / "validation_results.csv")
    merged = cv.merge(validation, on=["pathway", "model_family"], suffixes=("_cv", "_val"))
    merged = merged[(merged["experiment_id_cv"] == experiment_id) & (merged["model_family"].isin(FAMILIES))]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    for axis, pathway in zip(axes, ("A_multilead", "B_single_lead"), strict=True):
        rows = merged[merged["pathway"] == pathway].sort_values("model_family")
        x = np.arange(len(rows))
        axis.bar(x - 0.19, rows["roc_auc_cv"], 0.38, label="grouped CV ROC-AUC", color="#4c72b0")
        axis.bar(x + 0.19, rows["roc_auc_val"], 0.38, label="validation ROC-AUC", color="#dd8452")
        axis.set_xticks(x, rows["model_family"].str.replace("_", "\n"), fontsize=7)
        axis.set_ylim(0, 1.05)
        axis.set_title(PATHWAY_LABELS[pathway])
        axis.legend(fontsize=8)
    axes[0].set_ylabel("ROC-AUC")
    fig.suptitle("Training grouped-CV and validation performance")
    return save(fig, "fig10_training_validation", output)


def reliability_figure(experiment_id: str, output: Path) -> list[Path]:
    cache_dir = experiment_dir(experiment_id) / "configs"
    fig, axes = plt.subplots(2, 4, figsize=(12, 6.2), sharex=True, sharey=True)
    for row_index, pathway in enumerate(("A_multilead", "B_single_lead")):
        for column_index, family in enumerate(FAMILIES):
            axis = axes[row_index, column_index]
            record = read_json(cache_dir / f"{pathway}__{family}.json")
            reliability = record["calibration"]["validation_calibrated"]["reliability"]
            centers = np.asarray(reliability["bin_center"], dtype=float)
            observed = np.asarray(reliability["observed"], dtype=float)
            counts = np.asarray(reliability["count"], dtype=int)
            valid = np.isfinite(observed) & (counts > 0)
            axis.plot([0, 1], [0, 1], linestyle="--", color="grey", linewidth=0.8)
            axis.plot(centers[valid], observed[valid], marker="o", markersize=3, color=COLOURS[family])
            axis.set_title(family.replace("_", "\n"), fontsize=8)
    axes[0, 0].set_ylabel("Observed MI fraction")
    axes[1, 0].set_ylabel("Observed MI fraction")
    for axis in axes[1]:
        axis.set_xlabel("Mean predicted MI probability")
    fig.suptitle("Validation-fold reliability diagrams (calibration fitted on training OOF predictions)")
    return save(fig, "fig11_reliability", output)


def benchmark_figure(output: Path, kind: str, number: str, title: str, ylabel: str) -> list[Path]:
    if kind == "latency":
        data = read_json(metrics_dir() / "inference_benchmark.json")["models"]
        values = {mid: item["single_record_median_ms"] for mid, item in data.items()}
    else:
        data = read_json(metrics_dir() / "training_performance.json")["models"]
        values = dict(data)
    rows = sorted(
        ((mid, value) for mid, value in values.items() if mid.split("__")[1] in FAMILIES),
        key=lambda item: (item[0].split("__")[0], FAMILIES.index(item[0].split("__")[1])),
    )
    fig, axis = plt.subplots(figsize=(10, 4.6))
    labels = [f"{mid.split('__')[0][0]}: {mid.split('__')[1].replace('_', ' ')}" for mid, _ in rows]
    colours = [COLOURS[mid.split("__")[1]] for mid, _ in rows]
    axis.bar(labels, [value for _, value in rows], color=colours)
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.tick_params(axis="x", labelrotation=45, labelsize=7)
    return save(fig, f"fig{number}_{kind}", output)


def pathway_comparison_figure(frame: pd.DataFrame, output: Path) -> list[Path]:
    subset = frame[frame["model_family"].isin(FAMILIES)]
    pivoted = subset.pivot(index="model_family", columns="pathway", values=["roc_auc", "recall", "average_precision"])
    fig, axis = plt.subplots(figsize=(9.5, 4.8))
    x = np.arange(len(pivoted))
    width = 0.25
    for offset, (metric, colour) in enumerate(
        (("roc_auc", "#1f77b4"), ("recall", "#2ca02c"), ("average_precision", "#ff7f0e"))
    ):
        axis.bar(
            x + (offset - 1) * width, pivoted[(metric, "A_multilead")], width, label=f"{metric} clinical", color=colour
        )
        axis.bar(
            x + offset * width,
            pivoted[(metric, "B_single_lead")],
            width,
            label=f"{metric} wearable",
            color=colour,
            alpha=0.45,
            hatch="//",
        )
    axis.set_xticks(x, pivoted.index.str.replace("_", "\n"), fontsize=8)
    axis.set_ylabel("Metric value")
    axis.set_title("Clinical multi-lead versus wearable-compatible single-lead models")
    axis.legend(fontsize=6.5, ncol=3)
    return save(fig, "fig14_pathway_comparison", output)


def confidence_interval_figure(output: Path) -> list[Path]:
    data = pd.read_csv(metrics_dir() / "confidence_intervals.csv")
    metrics = ("roc_auc", "recall", "specificity", "f1", "average_precision")
    fig, axes = plt.subplots(1, len(metrics), figsize=(15, 4.4), sharey=True)
    for axis, metric in zip(axes, metrics, strict=True):
        rows = data[(data["metric"] == metric) & (data["model_id"].str.contains("__logistic|__random|__xgboost|__mlp"))]
        if rows.empty:
            axis.set_title(metric)
            continue
        y = np.arange(len(rows))
        axis.errorbar(
            rows["point"],
            y,
            xerr=[rows["point"] - rows["ci_low"], rows["ci_high"] - rows["point"]],
            fmt="o",
            markersize=3,
            capsize=2,
            color="#1f77b4",
        )
        axis.set_yticks(
            y,
            [f"{row.model_id.split('__')[0][0]}-{row.model_id.split('__')[1][:4]}" for row in rows.itertuples()],
            fontsize=5.5,
        )
        axis.set_title(metric, fontsize=9)
        axis.set_xlim(0, 1.05)
    fig.suptitle("Held-out metrics with 95% patient-clustered bootstrap intervals")
    return save(fig, "fig15_confidence_intervals", output)


def mlp_convergence_figure(experiment_id: str, output: Path) -> list[Path]:
    fig, axis = plt.subplots(figsize=(7.2, 4.8))
    plotted = 0
    for pathway in ("A_multilead", "B_single_lead"):
        artifact = experiment_dir(experiment_id) / "artifacts" / f"{pathway}__mlp__v1.joblib"
        if not artifact.exists():
            continue
        model = load_frozen_model(artifact)
        curve = getattr(model.pipeline.named_steps["model"], "loss_curve_", None)
        if curve is None or len(curve) == 0:
            continue
        axis.plot(np.arange(1, len(curve) + 1), curve, label=PATHWAY_LABELS[pathway])
        plotted += 1
    if plotted:
        axis.set_xlabel("Iterations (full grouped training fold; no random record-level early stopping)")
        axis.set_ylabel("Mean squared error loss")
        axis.set_title("MLP training convergence")
        axis.legend(fontsize=8)
    else:
        axis.text(0.5, 0.5, "No convergence curve recorded by the fitted MLP estimators", ha="center")
    return save(fig, "fig16_mlp_convergence", output)


def generate_all(experiment_id: str, output: Path | None = None) -> list[Path]:
    setup_style()
    output = output or figures_dir()
    output.mkdir(parents=True, exist_ok=True)
    manifest = canonical_manifest(experiment_id)
    frame = compare_table(experiment_id)
    written: list[Path] = []
    written += grouped_bar(
        frame, output, "fig01_clinical_model_comparison", "A_multilead", "Clinical multi-lead held-out model comparison"
    )
    written += grouped_bar(
        frame,
        output,
        "fig02_wearable_model_comparison",
        "B_single_lead",
        "Wearable-compatible held-out model comparison",
    )
    for pathway in ("A_multilead", "B_single_lead"):
        written += curve_figure(experiment_id, manifest, pathway, "roc", output)
        written += curve_figure(experiment_id, manifest, pathway, "pr", output)
    written += confusion_figure(output)
    written += sensitivity_specificity_figure(frame, output)
    written += threshold_figure(experiment_id, output)
    written += training_comparison_figure(experiment_id, output)
    written += reliability_figure(experiment_id, output)
    written += benchmark_figure(output, "latency", "12", "Model-only inference latency", "Milliseconds per record")
    written += benchmark_figure(output, "duration", "13", "Model training duration", "Seconds")
    written += pathway_comparison_figure(frame, output)
    written += confidence_interval_figure(output)
    written += mlp_convergence_figure(experiment_id, output)
    return written
