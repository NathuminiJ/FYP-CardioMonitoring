"""Phase 3 feature figures: delineation agreement, missingness, distributions, correlation and lead II quality."""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from ml_engine.config import ProcessingConfig
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B, feature_columns
from ml_engine.pipeline.delineation_validation import COMPARISONS, agreement
from ml_engine.pipeline.feature_qa import HIGH_CORRELATION
from ml_engine.pipeline.figures.common import (
    CLASS_COLOURS,
    CLASS_NAMES,
    EXCLUDED_COLOUR,
    ConsistencyError,
    FigureData,
    FigureOutput,
    train_primary,
)
from ml_engine.pipeline.figures.phase3_signal import close

LEADS = ("I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6")
BLAND_ALTMAN = (
    ("A_qrs_ms", "QRS duration - 12-lead delineation", "ms"),
    ("B_qrs_ms", "QRS duration - lead II only", "ms"),
    ("A_qt_ms", "QT interval - 12-lead delineation", "ms"),
    ("B_qt_ms", "QT interval - lead II only", "ms"),
    ("A_hr_bpm", "Heart rate - consensus R peaks", "beats/min"),
    ("A_st_j0_II_mv", "ST amplitude at J, lead II", "mV"),
)
# Short panel titles; the full definitions are in the feature dictionary
DISTRIBUTION_FEATURES = {
    "sl__hr_bpm": "Heart rate (60 / median RR)",
    "sl__rmssd_ms": "RMSSD (10-s record, not clinical HRV)",
    "sl__qrs_dur_ms": "QRS duration (median beat)",
    "sl__qtc_bazett_ms": "QTc, Bazett",
    "sl__q_amp_mv": "Q-wave amplitude (vs PR baseline)",
    "sl__r_amp_mv": "R-wave amplitude (vs PR baseline)",
    "sl__st_j0_mv": "ST level at J point (vs PR baseline)",
    "sl__st_j60_mv": "ST level at J + 60 ms (vs PR baseline)",
    "sl__t_amp_mv": "T-wave amplitude, signed (vs PR baseline)",
    "sl__p_amp_mv": "P-wave amplitude, signed (vs PR baseline)",
    "sl__spec_entropy": "Spectral entropy, 0.5-40 Hz",
    "sl__rbp_5_15": "Relative power, 5-15 Hz (QRS band)",
}
CLASS_ORDER = (0, 1)


def _class_legend(fig: Figure, extra: list | None = None) -> None:
    handles = [Line2D([], [], color=CLASS_COLOURS[c], linewidth=2, label=CLASS_NAMES[c]) for c in CLASS_ORDER]
    fig.legend(handles=handles + (extra or []), loc="outside lower center", ncols=len(handles) + len(extra or []),
               frameon=False)  # fmt: skip


def fig_bland_altman(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    directory = data.layout.reports_dir / "delineation_validation"
    table = data.table(directory / "delineation_vs_12sl_records.parquet")
    summary = data.json(directory / "delineation_validation.json")
    fraction = config.features.qrs_slope_fraction
    stored_block = summary["agreement"]["validation"][f"{fraction:g}"]
    rows = table[table["partition"].eq("validation") & np.isclose(table["qrs_slope_fraction"], fraction)]
    fig = Figure(figsize=(12.5, 7.8), layout="constrained")
    axes = fig.subplots(2, 3).ravel()
    reported: dict = {}
    for ax, (name, title, unit) in zip(axes, BLAND_ALTMAN, strict=True):
        reference, tolerances = COMPARISONS[name]
        recomputed = agreement(rows[name], rows[reference], tolerances)
        if any(not close(value, stored_block[name].get(key)) for key, value in recomputed.items()):
            raise ConsistencyError(f"Bland-Altman statistics for {name} differ from delineation_validation.json")
        paired = pd.DataFrame(
            {
                "ours": rows[name].astype(float),
                "ref": rows[reference].astype(float),
                "label": rows["label_mi_primary"].astype("Int8").fillna(-1).astype(int),
            }
        ).dropna(subset=["ours", "ref"])
        mean, diff = (paired["ours"] + paired["ref"]) / 2, paired["ours"] - paired["ref"]
        bias, low, high = recomputed["bias"], recomputed["loa_low"], recomputed["loa_high"]
        x_lim = np.percentile(mean, [0.5, 99.5])
        y_lim = np.percentile(diff, [0.5, 99.5])
        y_lim = (min(y_lim[0], low), max(y_lim[1], high))
        pad_x, pad_y = 0.04 * (x_lim[1] - x_lim[0]), 0.08 * (y_lim[1] - y_lim[0])
        inside = mean.between(x_lim[0], x_lim[1]) & diff.between(y_lim[0], y_lim[1])
        for label, colour in ((-1, EXCLUDED_COLOUR), (0, CLASS_COLOURS[0]), (1, CLASS_COLOURS[1])):
            mask = paired["label"].eq(label)
            ax.scatter(mean[mask], diff[mask], s=5, alpha=0.35, color=colour, linewidths=0, rasterized=True)
        ax.axhline(0, color="black", linewidth=0.5)
        ax.axhline(bias, color="black", linewidth=1.1)
        for level in (low, high):
            ax.axhline(level, color="black", linestyle="--", linewidth=0.9)
        ax.set(xlim=(x_lim[0] - pad_x, x_lim[1] + pad_x), ylim=(y_lim[0] - pad_y, y_lim[1] + pad_y))
        ax.set(xlabel=f"Mean of pipeline and 12SL ({unit})", ylabel=f"Pipeline - 12SL ({unit})", title=title)
        digits = 3 if unit == "mV" else 1
        ax.text(
            0.02,
            0.97,
            f"n = {recomputed['n_paired']:,} (coverage {100 * recomputed['coverage']:.1f}%)\n"
            f"bias {bias:+.{digits}f}, 95% LoA [{low:+.{digits}f}, {high:+.{digits}f}]\n"
            f"MAE {recomputed['mae']:.{digits}f}; {int((~inside).sum())} points outside view",
            transform=ax.transAxes,
            va="top",
            fontsize=7,
            bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none"},
        )
        reported[name] = {k: recomputed[k] for k in ("n_paired", "coverage", "bias", "loa_low", "loa_high", "mae")}
    extra = [Line2D([], [], marker="o", linestyle="none", color=EXCLUDED_COLOUR, label="outside primary cohort")]
    _class_legend(fig, extra)
    fig.suptitle(
        f"Agreement of automatic delineation with the PTB-XL+ GE 12SL reference: validation fold 9, all "
        f"{len(rows):,} records (QRS slope fraction {fraction:g})"
    )
    caption = (
        "Bland-Altman plots: solid line = mean difference (bias), dashed = bias +/- 1.96 SD. The slope fraction was "
        "selected on 1,000 training records only; fold 9 is reported here as an independent check and fold 10 was "
        "not used. Pipeline intervals are quantised to 10 ms by the 100 Hz sampling rate (horizontal banding). The "
        "view is limited to the 0.5-99.5th percentiles; all statistics use every paired record and were verified "
        "against delineation_validation.json."
    )
    return FigureOutput(fig, "Delineation agreement with 12SL", caption, {"fraction": fraction, "agreement": reported})


def _base_name(feature: str) -> str:
    prefix, _, rest = feature.partition("__")
    return rest if prefix in LEADS else feature


def fig_missingness(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    fig = Figure(figsize=(12.5, 8.2), layout="constrained")
    axes = fig.subplots(1, 2)
    details: dict = {}
    for ax, pathway, panel in ((axes[0], PATHWAY_B, "a"), (axes[1], PATHWAY_A, "b")):
        table = train_primary(data.ml_ready(pathway))
        features = feature_columns(pathway)
        by_class = pd.DataFrame({c: table.loc[table["label"].eq(c), features].isna().mean() for c in CLASS_ORDER})
        stored = data.table(data.layout.reports_dir / f"missingness_train_pathway_{pathway}.parquet")
        stored = stored.set_index("feature_name")
        for c, column in ((0, "missing_fraction_train_non_mi"), (1, "missing_fraction_train_mi")):
            if not np.allclose(by_class[c].to_numpy(), stored.loc[features, column].to_numpy(), atol=1e-12):
                raise ConsistencyError(f"{pathway} missingness differs from the feature-QA training report")
        if pathway == PATHWAY_A:
            grouped = by_class.groupby(by_class.index.map(_base_name), sort=False)
            shown, spread = grouped.mean(), (grouped.min(), grouped.max())
        else:
            shown, spread = by_class.rename(index=lambda f: f.removeprefix("sl__")), None
        nonzero = shown[(shown > 0).any(axis=1)].sort_values(1, ascending=True)
        y = np.arange(len(nonzero))
        for offset, c in ((-0.2, 0), (0.2, 1)):
            values = 100 * nonzero[c].to_numpy()
            error = None
            if spread is not None:
                low, high = 100 * spread[0].loc[nonzero.index, c], 100 * spread[1].loc[nonzero.index, c]
                error = np.vstack([values - low.to_numpy(), high.to_numpy() - values])
            ax.barh(y + offset, values, height=0.4, color=CLASS_COLOURS[c], xerr=error,
                    error_kw={"elinewidth": 0.6, "ecolor": "#444444"})  # fmt: skip
        ax.set_yticks(y, nonzero.index, fontsize=7)
        ax.set_xlabel("Missing values in training records (%)")
        zero = int((shown == 0).all(axis=1).sum())
        what = "base features" if pathway == PATHWAY_A else "features"
        detail = "mean over 12 leads, whiskers: lead range; " if pathway == PATHWAY_A else ""
        further = what if zero != 1 else what.removesuffix("s")
        ax.set_title(f"({panel}) Pathway {pathway[0]}: {len(nonzero)} {what} with missing values\n"
                     f"({detail}{zero} further {further} complete)", fontsize=9)  # fmt: skip
        details[pathway] = {
            "training_records": len(table),
            "features": len(features),
            "features_with_missing": int((by_class > 0).any(axis=1).sum()),
            "max_missing_fraction": float(by_class.max().max()),
        }
    _class_legend(fig)
    fig.suptitle("Missing feature values by class (training folds 1-8, primary cohort)")
    caption = (
        "Values are missing by design when they cannot be measured reliably (e.g. no QT when the T wave is flat "
        "or the T end is not found, no RMSSD with fewer than 5 valid RR intervals, morphology withheld for "
        "implausible QRS boundaries); they are never imputed in Phase 3. Differences between classes indicate "
        "informative missingness, to be handled inside the Phase 4 training pipeline. Values match the feature-QA "
        "training report."
    )
    return FigureOutput(fig, "Feature missingness", caption, details)


def histogram_edges(values: np.ndarray, bins: int = 40, max_levels: int = 60) -> np.ndarray:
    """Bin edges over the pooled 1st-99th percentile; quantised features get one bin per observed level."""
    low, high = np.percentile(values, [1, 99])
    if high <= low:
        low, high = low - 0.5, high + 0.5
    levels = np.unique(values[(values >= low) & (values <= high)])
    if 1 < levels.size <= max_levels:
        middle = (levels[1:] + levels[:-1]) / 2
        return np.concatenate([[levels[0] - (middle[0] - levels[0])], middle, [levels[-1] + (levels[-1] - middle[-1])]])
    return np.linspace(low, high, bins + 1)


def fig_feature_distributions(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    table = train_primary(data.ml_ready(PATHWAY_B))
    dictionary = data.feature_dictionary.set_index("feature_name")
    missing = [f for f in DISTRIBUTION_FEATURES if f not in table.columns or f not in dictionary.index]
    if missing:
        raise ConsistencyError(f"distribution features not in pathway B: {missing}")
    fig = Figure(figsize=(12.5, 8.6), layout="constrained")
    axes = fig.subplots(3, 4).ravel()
    details: dict = {}
    for ax, feature in zip(axes, DISTRIBUTION_FEATURES, strict=True):
        pooled = table[feature].dropna().to_numpy(dtype=float)
        edges = histogram_edges(pooled)
        entry: dict = {}
        for c in CLASS_ORDER:
            values = table.loc[table["label"].eq(c), feature].dropna().to_numpy(dtype=float)
            ax.hist(values, bins=edges, density=True, histtype="step", linewidth=1.3, color=CLASS_COLOURS[c])
            median = float(np.median(values)) if values.size else float("nan")
            ax.axvline(median, color=CLASS_COLOURS[c], linestyle=":", linewidth=1)
            total = int(table["label"].eq(c).sum())
            entry[CLASS_NAMES[c]] = {"n": int(values.size), "missing_fraction": 1 - values.size / total,
                                     "median": median, "q1": float(np.percentile(values, 25)),
                                     "q3": float(np.percentile(values, 75))}  # fmt: skip
        unit = dictionary.loc[feature, "unit"]
        label = feature.removeprefix("sl__")
        ax.set_xlabel(f"{label} ({unit})" if unit != "dimensionless" else label, fontsize=8)
        ax.set_title(DISTRIBUTION_FEATURES[feature], fontsize=8.5)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.3)  # headroom so the annotation box does not hide the peaks
        ax.set_yticks([])
        missing_text = " / ".join(f"{100 * entry[CLASS_NAMES[c]]['missing_fraction']:.0f}%" for c in (1, 0))
        ax.text(0.98, 0.97, f"missing MI / non-MI:\n{missing_text}", transform=ax.transAxes, ha="right", va="top",
                fontsize=6.5, bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none"})  # fmt: skip
        details[feature] = entry
    axes[0].set_ylabel("Density")
    extra = [Line2D([], [], color="black", linestyle=":", label="class median")]
    _class_legend(fig, extra)
    fig.suptitle(
        f"Pathway B (lead {config.features.single_lead}) feature distributions by class: training folds 1-8, "
        f"primary cohort ({int(table['label'].eq(1).sum()):,} MI-annotated, {int(table['label'].eq(0).sum()):,} non-MI)"
    )
    caption = (
        "Step histograms (density) over the pooled 1st-99th percentile range; quantised features (e.g. intervals "
        "in 10 ms steps) use one bin per observed value. Heart rate is derived from 10 ms-quantised RR intervals, "
        "so its histogram shows a comb pattern that is a sampling artefact, not a physiological finding. "
        "Descriptive only: no feature was selected or removed on "
        "the basis of these distributions, and validation/test records are not shown. Ten-second HRV measures "
        "(RMSSD) are short-record descriptors, not clinical HRV."
    )
    return FigureOutput(fig, "Single-lead feature distributions", caption, details)


def fig_correlation(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    table = train_primary(data.ml_ready(PATHWAY_B))
    features = feature_columns(PATHWAY_B)
    correlation = table[features].rank().corr(method="pearson", min_periods=100)
    # pandas >= 3 keeps the masked (NaN) cells when stacking, so drop them to count each feature pair once
    upper = correlation.where(np.triu(np.ones(correlation.shape, dtype=bool), k=1)).stack().dropna()
    stored = data.table(data.layout.reports_dir / f"high_correlation_pairs_train_pathway_{PATHWAY_B}.parquet")
    high = upper[upper.abs() >= HIGH_CORRELATION]
    if len(high) != len(stored):
        raise ConsistencyError(
            f"{len(high)} pairs with |rho| >= {HIGH_CORRELATION} but the QA report lists {len(stored)}"
        )
    fig = Figure(figsize=(11.5, 10), layout="constrained")
    ax = fig.subplots()
    image = ax.imshow(correlation.to_numpy(), cmap="RdBu_r", norm=TwoSlopeNorm(0, -1, 1), interpolation="nearest")
    labels = [f.removeprefix("sl__") for f in features]
    ax.set_xticks(range(len(labels)), labels, rotation=90, fontsize=6)
    ax.set_yticks(range(len(labels)), labels, fontsize=6)
    fig.colorbar(image, ax=ax, shrink=0.75, label="Spearman rank correlation (rho)")
    over_90 = int((upper.abs() >= 0.9).sum())
    ax.set_title(
        f"Pathway B feature correlation, training folds 1-8 ({len(table):,} records): {len(upper):,} pairs, "
        f"{over_90} with |rho| >= 0.9, {len(high)} with |rho| >= {HIGH_CORRELATION:g}",
        fontsize=9,
    )
    caption = (
        "Spearman correlation (ranks, pairwise complete, at least 100 shared values) in feature-registry order. Highly "
        "correlated groups (amplitude statistics; heart rate and RR interval) are expected by construction. Redundancy "
        "is reported here but resolved only inside Phase 4 training folds; no feature was removed in Phase 3."
    )
    details = {"pairs": int(len(upper)), "pairs_abs_ge_0.9": over_90, f"pairs_abs_ge_{HIGH_CORRELATION:g}": len(high)}
    return FigureOutput(fig, "Single-lead feature correlation", caption, details)


def fig_lead_quality(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    q = config.quality
    lead = config.features.single_lead
    records = train_primary(data.records_with_quality())
    metrics = (
        ("bas_sqi", "Baseline power ratio (basSQI)", q.bas_sqi_min, "min"),
        ("p_sqi", "QRS-band power ratio (pSQI)", q.p_sqi_min, "min"),
        ("hf_ratio", "High-frequency power ratio", q.hf_ratio_max, "max"),
        ("b_sqi", "Detector agreement (bSQI)", q.b_sqi_min, "min"),
        ("k_sqi", "Kurtosis (kSQI, descriptive only)", None, None),
        ("rr_implausible_frac", "Implausible RR fraction", q.implausible_rr_fraction_max, "max"),
    )
    fig = Figure(figsize=(12.5, 7.4), layout="constrained")
    axes = fig.subplots(2, 3).ravel()
    details: dict = {}
    for ax, (metric, title, threshold, kind) in zip(axes, metrics, strict=True):
        column = f"sqi__{lead}__{metric}"
        pooled = records[column].dropna().to_numpy(dtype=float)
        bounded = metric == "rr_implausible_frac"  # almost always exactly 0: show the rare tail on a log axis
        edges = np.linspace(0.0, 1.5 * threshold, 31) if bounded else histogram_edges(pooled, bins=50, max_levels=25)
        entry: dict = {}
        for c in CLASS_ORDER:
            values = records.loc[records["label"].eq(c), column].dropna().to_numpy(dtype=float)
            ax.hist(values, bins=edges, density=True, histtype="step", linewidth=1.3, color=CLASS_COLOURS[c])
            flagged = None
            if threshold is not None:
                flagged = float(np.mean(values < threshold) if kind == "min" else np.mean(values > threshold))
            entry[CLASS_NAMES[c]] = {"n": int(values.size), "median": float(np.median(values)), "flagged": flagged}
        text = f"n = {len(pooled):,}"
        if threshold is not None:
            ax.axvline(threshold, color="black", linestyle="--", linewidth=1)
            flags = " / ".join(f"{100 * entry[CLASS_NAMES[c]]['flagged']:.1f}%" for c in (1, 0))
            text = f"{'<' if kind == 'min' else '>'} {threshold:g} flagged\nMI / non-MI: {flags}"
        ax.text(0.98, 0.97, text, transform=ax.transAxes, ha="right", va="top", fontsize=7,
                bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none"})  # fmt: skip
        ax.set(title=title, xlabel=metric, yticks=[])
        if not bounded:
            ax.set_ylim(0, ax.get_ylim()[1] * 1.3)
        if bounded:
            ax.set_yscale("log")
            ax.set_yticks([], minor=True)
            ax.set_title(f"{title} (log density)")
        details[metric] = entry
    axes[0].set_ylabel("Density")
    extra = [Line2D([], [], color="black", linestyle="--", label="soft-flag threshold")]
    _class_legend(fig, extra)
    fig.suptitle(
        f"Lead {lead} signal-quality indices by class: training folds 1-8, primary cohort ({len(records):,} records)"
    )
    caption = (
        "Each threshold raises a soft flag (one flag: 'acceptable', two or more: 'poor'); only hard failures (missing, "
        "flat, saturated or absent signal) make a lead unusable, so abnormal but genuine morphology is not discarded "
        "as noise. Flag rates are shown per class so that any quality-related selection bias is visible; kurtosis is "
        "reported but never used as a flag because pathological QRS morphology changes it."
    )
    return FigureOutput(fig, "Lead II signal-quality indices", caption, details)
