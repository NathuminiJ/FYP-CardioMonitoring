"""Phase 2 cohort figures: classes, superclasses, demographics, missing metadata, folds and records per patient."""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from ml_engine.config import ProcessingConfig
from ml_engine.pipeline.figures.common import (
    CLASS_COLOURS,
    CLASS_NAMES,
    EXCLUDED_COLOUR,
    MI_COLOUR,
    NON_MI_COLOUR,
    PARTITIONS,
    SUPERCLASS_COLOURS,
    SUPERCLASS_ORDER,
    ConsistencyError,
    FigureData,
    FigureOutput,
    bar_labels,
    binary_label,
    percent,
    train_primary,
)

PRIMARY = "primary_mi_vs_rest"
SENSITIVITY = "sensitivity_mi_vs_norm"
PRE_SIGNAL_STAGES = ("label_eligibility", "population_eligibility")
REASON_NAMES = {
    "mi_uncertain_low_likelihood": "excluded: MI statement <50% likelihood",
    "no_diagnostic_statement": "excluded: no diagnostic statement",
    "age_under_18_outside_target_population": "excluded: age <18 years",
    "control_normal_low_likelihood": "excluded: NORM likelihood <50%",
    "control_not_pure_normal": "excluded: control not purely normal",
}
NEUTRAL = "#4D4D4D"
MISSING_GROUPS = (
    ("Demographics", "#0072B2", ("age", "sex", "height", "weight")),
    ("Recording", "#009E73", ("site", "device", "recording_date", "nurse", "validated_by")),
    ("Clinical fields (blank = not stated)", "#CC79A7", ("heart_axis", "infarction_stadium1", "infarction_stadium2")),
    (
        "Signal annotations (blank = none reported)",
        "#E69F00",
        ("baseline_drift", "static_noise", "burst_noise", "electrodes_problems", "extra_beats", "pacemaker"),
    ),
)


def partition_folds(records: pd.DataFrame) -> dict[str, list[int]]:
    mapping = records.groupby("strat_fold")["partition"].unique()
    if (mapping.map(len) != 1).any():
        raise ConsistencyError("an official fold is assigned to more than one partition")
    folds = {part: sorted(int(f) for f, p in mapping.items() if p[0] == part) for part in PARTITIONS}
    return {part: values for part, values in folds.items() if values}


def partition_label(part: str, folds: list[int]) -> str:
    span = f"fold {folds[0]}" if len(folds) == 1 else f"folds {folds[0]}-{folds[-1]}"
    return f"{part}\n({span})"


def _cohort_bars(ax, records: pd.DataFrame, in_column: str, label_column: str, title: str, negative: str) -> list:
    folds = partition_folds(records)
    rows = []
    for part in folds:
        subset = records[records["partition"].eq(part) & records[in_column].astype(bool)]
        labels = binary_label(subset[label_column])
        rows.append(
            {
                "partition": part,
                "mi": int(labels.eq(1).sum()),
                "non_mi": int(labels.eq(0).sum()),
                "patients": int(subset["patient_id"].nunique()),
            }
        )
    x = np.arange(len(rows))
    neg = np.array([r["non_mi"] for r in rows])
    pos = np.array([r["mi"] for r in rows])
    ax.bar(x, neg, color=NON_MI_COLOUR, label=negative)
    ax.bar(x, pos, bottom=neg, color=MI_COLOUR, label=CLASS_NAMES[1])
    for xi, row in zip(x, rows, strict=True):
        total = row["mi"] + row["non_mi"]
        text = f"{total:,} records\n{row['patients']:,} patients\nMI {percent(row['mi'], total):.1f}%"
        ax.annotate(text, (xi, total), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=7)
    ax.set_xticks(x, [partition_label(r["partition"], folds[r["partition"]]) for r in rows])
    ax.set_ylim(0, (pos + neg).max() * 1.32)
    ax.set_ylabel("ECG records")
    ax.set_title(title)
    ax.legend(loc="upper right", frameon=False)
    return rows


def fig_class_distribution(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    pre = data.pre_signal_exclusions
    labels = binary_label(records["primary_mi_vs_rest_label"])
    included = records["in_primary_mi_vs_rest"].astype(bool)
    n_mi, n_non = int((included & labels.eq(1)).sum()), int((included & labels.eq(0)).sum())
    reasons = pre.loc[pre["cohort"].eq(PRIMARY), "reason_code"].value_counts()
    if n_mi + n_non + int(reasons.sum()) != len(records) or int(reasons.sum()) != int((~included).sum()):
        raise ConsistencyError("primary cohort counts and pre-signal exclusions do not add up to the database")
    exclusions = data.exclusion_manifest
    signal_stage = exclusions[~exclusions["stage"].isin(PRE_SIGNAL_STAGES)].groupby("pathway").size().to_dict()

    fig = Figure(figsize=(11, 7.4), layout="constrained")
    mosaic = fig.subplot_mosaic([["a", "a"], ["b", "c"]], height_ratios=(1, 1.35))
    axes = [mosaic["a"], mosaic["b"], mosaic["c"]]
    names = [f"included: {CLASS_NAMES[1]}", f"included: {CLASS_NAMES[0]}", *[REASON_NAMES[r] for r in reasons.index]]
    counts = [n_mi, n_non, *reasons.tolist()]
    colours = [MI_COLOUR, NON_MI_COLOUR, *[EXCLUDED_COLOUR] * len(reasons)]
    y = np.arange(len(counts))[::-1]
    bars = axes[0].barh(y, counts, color=colours)
    bar_labels(axes[0], bars, [f"{c:,} ({percent(c, len(records)):.1f}%)" for c in counts], horizontal=True)
    axes[0].set_yticks(y, names)
    axes[0].set_xlim(0, max(counts) * 1.38)
    axes[0].set_xlabel("ECG records")
    axes[0].set_title(f"(a) Primary cohort: MI vs rest (all {len(records):,} records)")
    primary = _cohort_bars(
        axes[1], records, "in_primary_mi_vs_rest", "primary_mi_vs_rest_label", "(b) Primary cohort", CLASS_NAMES[0]
    )
    sensitivity = _cohort_bars(
        axes[2],
        records,
        "in_sensitivity_mi_vs_norm",
        "sensitivity_mi_vs_norm_label",
        "(c) Sensitivity cohort: MI vs normal",
        "purely normal control",
    )
    fig.suptitle("Binary MI target: class balance, label-eligibility exclusions and patient-level partitions")
    caption = (
        f"Primary cohort {n_mi + n_non:,} records ({n_mi:,} MI-annotated, {n_non:,} non-MI). MI-annotated means an MI "
        "diagnostic statement with likelihood >=50% (absence of an MI statement is not proof that MI is absent). "
        f"Signal-stage exclusions in this run: {signal_stage or 'none'}."
    )
    details = {"primary_counts": {"mi": n_mi, "non_mi": n_non}, "primary_exclusions": reasons.to_dict()}
    details.update({"primary_by_partition": primary, "sensitivity_by_partition": sensitivity})
    details["signal_stage_exclusions"] = signal_stage
    return FigureOutput(fig, "Binary class distribution", caption, details)


def fig_superclasses(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    sets = records["diagnostic_superclasses"].fillna("").astype(str)
    exploded = sets.str.split("|").explode()
    membership = exploded[exploded.ne("")].value_counts()
    n_none = int(sets.eq("").sum())
    if n_none != int((~records["has_diagnostic_statement"].astype(bool)).sum()):
        raise ConsistencyError("records without superclasses disagree with has_diagnostic_statement")
    combos = sets.replace("", "none").value_counts()
    top = combos.head(12)

    fig = Figure(figsize=(11, 4.4), layout="constrained")
    axes = fig.subplots(1, 2, width_ratios=(1, 1.4))
    order = [s for s in SUPERCLASS_ORDER if s in membership.index] + [
        s for s in membership.index if s not in SUPERCLASS_ORDER
    ]
    values = [int(membership[s]) for s in order] + [n_none]
    bars = axes[0].bar(
        range(len(values)), values, color=[SUPERCLASS_COLOURS.get(s, NEUTRAL) for s in order] + [EXCLUDED_COLOUR]
    )
    bar_labels(axes[0], bars, [f"{v:,}\n({percent(v, len(records)):.1f}%)" for v in values])
    axes[0].set_xticks(range(len(values)), [*order, "no diagnostic\nstatement"])
    axes[0].set_ylim(0, max(values) * 1.2)
    axes[0].set_ylabel("ECG records (multi-label: a record counts once per superclass)")
    axes[0].set_title("(a) Diagnostic superclass membership")

    def colour(combo: str) -> str:
        parts = combo.split("|")
        if "MI" in parts:
            return MI_COLOUR
        if parts == ["NORM"]:
            return SUPERCLASS_COLOURS["NORM"]
        return EXCLUDED_COLOUR if combo == "none" else NON_MI_COLOUR

    y = np.arange(len(top))[::-1]
    bars = axes[1].barh(y, top.values, color=[colour(c) for c in top.index])
    bar_labels(axes[1], bars, [f"{v:,}" for v in top.values], horizontal=True)
    axes[1].set_yticks(y, [c.replace("|", " + ") for c in top.index])
    axes[1].set_xlim(0, top.max() * 1.15)
    axes[1].set_xlabel("ECG records")
    axes[1].set_title(f"(b) 12 most frequent exact combinations (of {len(combos)})")
    handles = [
        Patch(color=MI_COLOUR, label="contains MI"),
        Patch(color=SUPERCLASS_COLOURS["NORM"], label="NORM only"),
        Patch(color=NON_MI_COLOUR, label="other abnormal"),
        Patch(color=EXCLUDED_COLOUR, label="no diagnostic statement"),
    ]
    axes[1].legend(handles=handles, loc="lower right", frameon=False)
    fig.suptitle("PTB-XL diagnostic superclasses (scp_statements.csv mapping, statements at any likelihood)")
    multi = int(sets.str.contains("|", regex=False).sum())
    caption = (
        f"{multi:,} records ({percent(multi, len(records)):.1f}%) carry more than one superclass; non-MI records are "
        "therefore not 'healthy' and include STTC, CD and HYP diagnoses."
    )
    details = {"membership": membership.to_dict(), "no_diagnostic_statement": n_none, "multi_superclass": multi}
    details["top_combinations"] = top.to_dict()
    return FigureOutput(fig, "Diagnostic superclass distribution", caption, details)


def fig_age(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    train = train_primary(records)
    bins = np.arange(0, 94, 2)
    fig = Figure(figsize=(10, 3.8), layout="constrained")
    axes = fig.subplots(1, 2)
    axes[0].hist(records["age_years"].dropna(), bins=bins, color=NEUTRAL)
    threshold = config.labels.min_age_years
    axes[0].axvline(threshold, color=MI_COLOUR, linestyle="--", linewidth=1.2, label=f"adult threshold ({threshold} y)")
    censored = int(records["age_censored"].sum())
    axes[0].annotate(
        f"{censored} ages >89 y are coded as {config.labels.age_censor_code}\nin PTB-XL; shown as "
        f"{config.labels.age_censored_value} y (censored)",
        (0.02, 0.97),
        xycoords="axes fraction",
        va="top",
        fontsize=7.5,
    )
    axes[0].set(xlabel="Age (years)", ylabel="ECG records", title=f"(a) All records (n={len(records):,})")
    axes[0].legend(loc="center left", frameon=False)
    medians = {}
    for label in (0, 1):
        ages = train.loc[train["label"].eq(label), "age_years"].dropna()
        medians[CLASS_NAMES[label]] = float(ages.median())
        name = f"{CLASS_NAMES[label]} (n={len(ages):,}, median {ages.median():.0f} y)"
        axes[1].hist(
            ages, bins=bins, density=True, histtype="step", linewidth=1.6, color=CLASS_COLOURS[label], label=name
        )
        axes[1].axvline(ages.median(), color=CLASS_COLOURS[label], linestyle=":", linewidth=1.2)
    axes[1].set(xlabel="Age (years)", ylabel="Density", title="(b) Training partition, primary cohort, by class")
    axes[1].legend(loc="upper left", frameon=False)
    fig.suptitle("Age distribution")
    caption = (
        "Panel (b) uses folds 1-8 only. Dotted lines mark class medians. Age is a potential confounder of MI status."
    )
    summary = records["age_years"].describe().round(2).to_dict()
    return FigureOutput(fig, "Age distribution", caption, {"all_records": summary, "train_medians": medians})


def fig_sex(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    patients = records.groupby("patient_id")["sex"].agg(["first", "nunique"])
    train = train_primary(records)
    categories = sorted(records["sex"].dropna().unique())
    by_records = records["sex"].value_counts()
    by_patients = patients["first"].value_counts()
    fig = Figure(figsize=(9.5, 3.8), layout="constrained")
    axes = fig.subplots(1, 2)
    x = np.arange(len(categories))
    for offset, series, name, shade in (
        (-0.2, by_records, "records", NEUTRAL),
        (0.2, by_patients, "patients", "#A6A6A6"),
    ):
        values = [int(series.get(c, 0)) for c in categories]
        bars = axes[0].bar(x + offset, values, width=0.4, color=shade, label=name)
        bar_labels(axes[0], bars, [f"{v:,}" for v in values])
    axes[0].set_xticks(x, categories)
    axes[0].set(ylabel="Count", title="(a) All records and unique patients")
    axes[0].legend(frameon=False)
    rows = {}
    for xi, sex in enumerate(categories):
        subset = train[train["sex"].eq(sex)]
        mi, non = int(subset["label"].eq(1).sum()), int(subset["label"].eq(0).sum())
        rows[sex] = {"mi": mi, "non_mi": non}
        axes[1].bar(xi, non, color=NON_MI_COLOUR, label=CLASS_NAMES[0] if xi == 0 else None)
        axes[1].bar(xi, mi, bottom=non, color=MI_COLOUR, label=CLASS_NAMES[1] if xi == 0 else None)
        axes[1].annotate(
            f"MI {percent(mi, mi + non):.1f}%",
            (xi, mi + non),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
        )
    axes[1].set_xticks(x, categories)
    axes[1].set(ylabel="ECG records", title="(b) Training partition, primary cohort")
    axes[1].set_ylim(0, max(r["mi"] + r["non_mi"] for r in rows.values()) * 1.3)
    axes[1].legend(frameon=False, loc="upper center", ncols=2)
    fig.suptitle("Sex distribution (PTB-XL coding 0 = male, 1 = female)")
    inconsistent = int(patients["nunique"].gt(1).sum())
    caption = f"Patients with inconsistent sex across records: {inconsistent}. Panel (b) uses folds 1-8 only."
    details = {"records": by_records.to_dict(), "patients": by_patients.to_dict(), "train_primary": rows}
    details["patients_with_inconsistent_sex"] = inconsistent
    return FigureOutput(fig, "Sex distribution", caption, details)


def fig_missing_metadata(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    database = data.database
    expected = {k: int(v) for k, v in data.dataset_validation.get("missing_metadata", {}).items()}
    missing = database.isna().sum()
    nonzero = {k: int(v) for k, v in missing.items() if v > 0}
    if nonzero != expected:
        raise ConsistencyError("missing-metadata counts differ from validation/dataset_validation.json")
    listed = {column for _, _, columns in MISSING_GROUPS for column in columns}
    groups = [(name, colour, [c for c in columns if c in database.columns]) for name, colour, columns in MISSING_GROUPS]
    other = [c for c in nonzero if c not in listed]
    if other:
        groups.append(("Other", NEUTRAL, other))
    names, values, colours = [], [], []
    for _, colour, columns in groups:
        for column in columns:
            names.append(column)
            values.append(int(missing[column]))
            colours.append(colour)
    n = len(database)
    shares = [percent(v, n) for v in values]
    fig = Figure(figsize=(8.5, 6.2), layout="constrained")
    ax = fig.subplots()
    y = np.arange(len(names))[::-1]
    bars = ax.barh(y, shares, color=colours)
    bar_labels(ax, bars, [f"{v:,} ({s:.1f}%)" for v, s in zip(values, shares, strict=True)], horizontal=True)
    ax.set_yticks(y, names)
    ax.set_xlim(0, 118)
    ax.set_xticks(np.arange(0, 101, 20))
    ax.set_xlabel(f"Missing values (% of {n:,} records)")
    fig.legend(
        handles=[Patch(color=colour, label=name) for name, colour, _ in groups],
        loc="outside lower center",
        ncols=2,
        frameon=False,
    )
    fig.suptitle("Missing metadata in ptbxl_database.csv")
    caption = (
        "A missing signal annotation means that no problem was reported, not that the signal was verified clean; a "
        "missing clinical field means 'not stated'. Age and sex are complete. Height and weight are not carried into "
        "the ML-ready tables. Counts match validation/dataset_validation.json."
    )
    return FigureOutput(
        fig, "Missing-data overview", caption, {"missing_counts": dict(zip(names, values, strict=True))}
    )


def fig_folds(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    folds = partition_folds(records)
    labels = binary_label(records["primary_mi_vs_rest_label"])
    included = records["in_primary_mi_vs_rest"].astype(bool)
    frame = pd.DataFrame(
        {
            "fold": records["strat_fold"].astype(int),
            "mi": included & labels.eq(1),
            "non_mi": included & labels.eq(0),
            "excluded": ~included,
            "patient_id": records["patient_id"],
        }
    )
    per_fold = frame.groupby("fold").agg(
        mi=("mi", "sum"), non_mi=("non_mi", "sum"), excluded=("excluded", "sum"), patients=("patient_id", "nunique")
    )
    fig = Figure(figsize=(11, 4), layout="constrained")
    axes = fig.subplots(1, 2, width_ratios=(1.6, 1))
    shades = {"train": "#F0F0F0", "validation": "#DCEAF5", "test": "#FBE3CF"}
    x = per_fold.index.to_numpy()
    for ax in axes:
        for part, members in folds.items():
            ax.axvspan(min(members) - 0.5, max(members) + 0.5, color=shades[part], zorder=0)
    axes[0].bar(x, per_fold["non_mi"], color=NON_MI_COLOUR, label=CLASS_NAMES[0], zorder=2)
    axes[0].bar(x, per_fold["mi"], bottom=per_fold["non_mi"], color=MI_COLOUR, label=CLASS_NAMES[1], zorder=2)
    top = per_fold["non_mi"] + per_fold["mi"]
    axes[0].bar(x, per_fold["excluded"], bottom=top, color=EXCLUDED_COLOUR, label="not in primary cohort", zorder=2)
    for xi, row in per_fold.iterrows():
        share = percent(row["mi"], row["mi"] + row["non_mi"])
        total = row["mi"] + row["non_mi"] + row["excluded"]
        axes[0].annotate(
            f"{share:.1f}%", (xi, total), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7
        )
    axes[0].set_xticks(x)
    axes[0].set_ylim(0, (top + per_fold["excluded"]).max() * 1.25)
    axes[0].set(xlabel="Official PTB-XL stratified fold", ylabel="ECG records")
    axes[0].set_title("(a) Records per fold (label: MI share of primary cohort)")
    handles, _ = axes[0].get_legend_handles_labels()
    handles += [
        Patch(color=shades[part], label=partition_label(part, members).replace("\n", " "))
        for part, members in folds.items()
    ]
    fig.legend(handles=handles, loc="outside lower center", ncols=len(handles), frameon=False, fontsize=7.5)
    bars = axes[1].bar(x, per_fold["patients"], color=NEUTRAL, zorder=2)
    bar_labels(axes[1], bars, [f"{v:,}" for v in per_fold["patients"]], fontsize=6.5)
    axes[1].set_xticks(x)
    axes[1].set_ylim(0, per_fold["patients"].max() * 1.25)
    axes[1].set(xlabel="Official PTB-XL stratified fold", ylabel="Unique patients", title="(b) Patients per fold")
    fig.suptitle("Official patient-separated stratified folds and the train / validation / test assignment")
    caption = (
        "All records of a patient share one fold in PTB-XL, so the partition is patient-level by construction; fold 10 "
        "is reserved for final testing and is not used for any preprocessing, selection or tuning decision."
    )
    details = {"per_fold": per_fold.astype(int).to_dict(orient="index"), "partition_folds": folds}
    return FigureOutput(fig, "Official fold distribution", caption, details)


def fig_records_per_patient(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    records = data.records()
    overlap = int(records.groupby("patient_id")["partition"].nunique().gt(1).sum())
    if overlap:
        raise ConsistencyError(f"{overlap} patients appear in more than one partition")
    per_patient = records.groupby("patient_id").size()
    distribution = per_patient.value_counts().sort_index()
    multi = per_patient[per_patient.ge(2)]
    fig = Figure(figsize=(10, 3.8), layout="constrained")
    axes = fig.subplots(1, 2, width_ratios=(1.4, 1))
    bars = axes[0].bar(distribution.index, distribution.values, color=NEUTRAL)
    axes[0].set_yscale("log")
    bar_labels(axes[0], bars, [f"{v:,}" for v in distribution.values], fontsize=6.5)
    axes[0].set_xticks(distribution.index)
    axes[0].set(xlabel="ECG records per patient", ylabel="Patients (log scale)")
    axes[0].set_title(f"(a) All {len(per_patient):,} patients")
    text = (
        f"{len(multi):,} patients ({percent(len(multi), len(per_patient)):.1f}%) have >=2 records\n"
        f"and contribute {int(multi.sum()):,} records ({percent(multi.sum(), len(records)):.1f}%).\n"
        f"Maximum {int(per_patient.max())} records per patient.\nPatients in more than one partition: {overlap}"
    )
    axes[0].annotate(text, (0.97, 0.97), xycoords="axes fraction", ha="right", va="top", fontsize=7.5)
    rows = []
    for part in PARTITIONS:
        counts = records[records["partition"].eq(part)].groupby("patient_id").size()
        rows.append(
            {"partition": part, "records": int(counts.sum()), "patients": len(counts), "multi": int(counts.ge(2).sum())}
        )
    shares = [percent(r["multi"], r["patients"]) for r in rows]
    bars = axes[1].bar(range(len(rows)), shares, color=NEUTRAL)
    bar_labels(axes[1], bars, [f"{r['records']:,} rec.\n{r['patients']:,} pat." for r in rows], fontsize=7)
    axes[1].set_xticks(range(len(rows)), [r["partition"] for r in rows])
    axes[1].set_ylim(0, max(shares) * 1.35)
    axes[1].set(ylabel="Patients with >=2 records (%)", title="(b) Repeat recordings per partition")
    fig.suptitle("Recordings per patient: why record-level random splitting would leak patient identity")
    caption = (
        "Repeated recordings of the same patient are correlated; all partitions and cross-validation folds are "
        "therefore assigned per patient, never per record."
    )
    details = {"distribution": {int(k): int(v) for k, v in distribution.items()}, "per_partition": rows}
    details["patients_in_multiple_partitions"] = overlap
    return FigureOutput(fig, "Recordings-per-patient distribution", caption, details)
