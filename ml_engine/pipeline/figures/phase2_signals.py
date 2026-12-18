"""Phase 2 signal figures: representative raw 12-lead ECGs, a filtering example and signal-quality distributions."""

from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator

from ml_engine.config import ProcessingConfig
from ml_engine.pipeline.figures.common import (
    CLASS_NAMES,
    MI_COLOUR,
    NON_MI_COLOUR,
    SQI_COLOURS,
    SQI_ORDER,
    ConsistencyError,
    FigureData,
    FigureOutput,
    display_lead,
    percent,
    select_representative,
    train_primary,
)
from ml_engine.preprocessing.filters import apply_filter, frequency_response
from ml_engine.ptbxl.metadata import NOISE_ANNOTATION_COLUMNS, parse_scp_codes

CLEAN_RULE = (
    "training partition, primary cohort, no PTB-XL noise annotation, pathway-A record SQI class 'good', "
    "report validated by a cardiologist"
)
POOL_RULES = {
    "normal": f"{CLEAN_RULE}, NORM-only diagnostic statements, non-MI label",
    "mi": f"{CLEAN_RULE}, MI statement with likelihood 100% (strict MI definition), MI label",
    "noisy": (
        "training partition, primary cohort, PTB-XL static-noise, burst-noise or electrode-problem annotation, and "
        "pathway A record SQI class below 'good' (fewer than 9 of 12 leads rated good), so that the human annotation "
        "and the automated assessment agree that the recording is degraded"
    ),
    "baseline_drift": (
        "training partition, primary cohort, PTB-XL baseline-drift annotation, single-lead (pathway B) SQI class not "
        "'unusable'"
    ),
}
ECG_GRID = {"major": "#EBA9A9", "minor": "#F8DEDE"}


def representative_pool(frame: pd.DataFrame, stream: str) -> pd.Series:
    """Eligible ecg_ids for a representative-waveform stream (``frame`` must come from ``train_primary``)."""
    clean = (
        ~frame["ann_any_noise"].astype(bool)
        & frame["sqi_record__A_class"].eq("good")
        & frame["validated_by_human"].astype(bool)
    )
    if stream == "normal":
        mask = clean & frame["negative_subtype"].eq("normal_only") & frame["pure_normal"].astype(bool)
        mask &= frame["label"].eq(0)
    elif stream == "mi":
        mask = clean & frame["label_mi_strict"].eq(1).fillna(False).astype(bool) & frame["label"].eq(1)
    elif stream == "noisy":
        annotated = frame[["ann_static_noise", "ann_burst_noise", "ann_electrodes_problems"]].astype(bool).any(axis=1)
        mask = annotated & frame["sqi_record__A_class"].ne("good")
    elif stream == "baseline_drift":
        mask = frame["ann_baseline_drift"].astype(bool) & frame["sqi_record__B_class"].ne("unusable")
    else:
        raise ValueError(f"unknown representative stream {stream!r}")
    return frame.loc[mask, "ecg_id"]


def statement_text(data: FigureData, ecg_id: int) -> str:
    codes = parse_scp_codes(data.database.loc[ecg_id, "scp_codes"])
    ordered = sorted(codes.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{code} ({likelihood:.0f}%)" for code, likelihood in ordered)


def _lead_list(text: str) -> str:
    """Readable PTB-XL annotation lead list (the source uses German 'alles' for all leads)."""
    return text.strip(" ,").replace("alles", "all leads ('alles')")


def _ecg_axes(ax, y_major: float = 1.0, y_minor: float = 0.5) -> None:
    ax.xaxis.set_major_locator(MultipleLocator(1.0))
    ax.xaxis.set_minor_locator(MultipleLocator(0.2))
    ax.yaxis.set_major_locator(MultipleLocator(y_major))
    ax.yaxis.set_minor_locator(MultipleLocator(y_minor))
    ax.grid(which="minor", color=ECG_GRID["minor"], linewidth=0.5)
    ax.grid(which="major", color=ECG_GRID["major"], linewidth=0.7)
    ax.set_axisbelow(True)


def twelve_lead_figure(data: FigureData, config: ProcessingConfig, stream: str, title: str) -> FigureOutput:
    frame = train_primary(data.records_with_quality())
    ecg_id, selection = select_representative(
        representative_pool(frame, stream), config.random_seed, stream, POOL_RULES[stream]
    )
    record = data.raw_record(ecg_id)
    quality = data.quality.set_index("ecg_id").loc[ecg_id]
    if int(quality["sqi_record__n_invalid_samples"]) != record.n_invalid_samples:
        raise ConsistencyError(f"ecg_id {ecg_id}: invalid-sample count differs from the signal quality report")
    signal = record.signal_mv
    finite = signal[np.isfinite(signal)]
    low, high = np.percentile(finite, [0.1, 99.9])
    pad = 0.15 * (high - low)
    ylim = (np.floor((low - pad) * 2) / 2, np.ceil((high + pad) * 2) / 2)
    times = np.arange(signal.shape[0]) / record.fs_hz

    fig = Figure(figsize=(10, 8), layout="constrained")
    axes = fig.subplots(6, 2, sharex=True, sharey=True)
    lead_classes = {}
    for index, lead in enumerate(record.leads):
        ax = axes[index % 6, index // 6]
        lead_class = str(quality[f"sqi__{lead}__class"])
        lead_classes[lead] = lead_class
        ax.plot(times, signal[:, index], color="black", linewidth=0.55)
        box = {"facecolor": "white", "edgecolor": SQI_COLOURS[lead_class], "boxstyle": "round,pad=0.2", "linewidth": 1}
        label = f"{display_lead(lead)}  SQI: {lead_class}"
        ax.text(0.006, 0.95, label, transform=ax.transAxes, va="top", ha="left", fontsize=7, bbox=box)
        _ecg_axes(ax)
    axes[0, 0].set_ylim(*ylim)
    axes[0, 0].set_xlim(0, signal.shape[0] / record.fs_hz)
    for ax in axes[-1, :]:
        ax.set_xlabel("Time (s)")
    for ax in axes[:, 0]:
        ax.set_ylabel("mV")
    annotations = {}
    if stream == "noisy":
        row = data.database.loc[ecg_id]
        annotations = {c: str(row[c]).strip() for c in NOISE_ANNOTATION_COLUMNS if pd.notna(row[c])}
    subtitle = f"SCP statements (likelihood): {statement_text(data, ecg_id)}"
    if annotations:
        noted = "; ".join(f"{column.replace('_', ' ')}: {_lead_list(leads)}" for column, leads in annotations.items())
        subtitle += f". PTB-XL noise annotation (leads as recorded): {noted}"
    statements = textwrap.fill(subtitle, 130)
    fold = int(data.records().set_index("ecg_id").loc[ecg_id, "strat_fold"])
    fig.suptitle(f"{title}: PTB-XL ecg_id {ecg_id} (fold {fold}), raw 100 Hz signal\n{statements}", fontsize=10)
    outside = int(np.sum((signal < ylim[0]) | (signal > ylim[1])))
    caption = (
        f"Raw, unfiltered signal. Labels give the per-lead SQI class computed by the pipeline (record class A: "
        f"{quality['sqi_record__A_class']}). Grid 0.2 s x 0.5 mV. Seeded draw from {selection['pool_size']:,} "
        f"eligible records ({POOL_RULES[stream]}). Samples outside the displayed range: {outside}."
    )
    if annotations:
        caption += f" PTB-XL noise annotations (lead lists as recorded): {annotations}."
    details = {"selection": selection, "lead_sqi_class": lead_classes, "record_class_A": quality["sqi_record__A_class"]}
    details.update({"statements": statement_text(data, ecg_id), "noise_annotations": annotations})
    details["samples_outside_display"] = outside
    return FigureOutput(fig, title, caption, details)


def fig_normal_ecg(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    return twelve_lead_figure(data, config, "normal", "Representative normal ECG")


def fig_mi_ecg(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    return twelve_lead_figure(data, config, "mi", "Representative MI-annotated ECG")


def fig_noisy_ecg(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    return twelve_lead_figure(data, config, "noisy", "Representative noisy ECG")


def best_lag(reference: np.ndarray, delayed: np.ndarray, max_lag: int, start: int) -> tuple[int, float]:
    """Delay (samples) maximising the correlation between ``reference`` and the delayed signal after ``start``."""
    best, best_r = 0, -np.inf
    for lag in range(max_lag + 1):
        a, b = reference[start : reference.size - lag], delayed[start + lag :]
        valid = np.isfinite(a) & np.isfinite(b)
        if valid.sum() < 10:
            continue
        r = float(np.corrcoef(a[valid], b[valid])[0, 1])
        if r > best_r:
            best, best_r = lag, r
    return best, best_r


def fig_raw_vs_filtered(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    frame = train_primary(data.records_with_quality())
    ecg_id, selection = select_representative(
        representative_pool(frame, "baseline_drift"), config.random_seed, "baseline_drift", POOL_RULES["baseline_drift"]
    )
    record = data.raw_record(ecg_id)
    lead = config.features.single_lead
    fs = record.fs_hz
    raw = record.lead(lead)
    limit = config.quality.max_missing_fraction
    zero_phase = apply_filter(raw, config.filters, zero_phase=True, max_missing_fraction=limit)
    causal = apply_filter(raw, config.filters, zero_phase=False, max_missing_fraction=limit)
    lag, lag_r = best_lag(zero_phase, causal, max_lag=int(0.2 * fs), start=int(2 * fs))
    response = frequency_response(config.filters, n_points=2048)
    qrs_delay_ms = float(np.interp(10.0, response["frequency_hz"], response["group_delay_ms"]))
    quality = data.quality.set_index("ecg_id").loc[ecg_id]
    times = np.arange(raw.size) / fs
    filters = config.filters

    fig = Figure(figsize=(10, 7.2), layout="constrained")
    grid = fig.add_gridspec(3, 1, height_ratios=(1, 1, 1.1))
    ax_raw = fig.add_subplot(grid[0])
    ax_zero = fig.add_subplot(grid[1], sharex=ax_raw)
    ax_zoom = fig.add_subplot(grid[2])
    ax_raw.plot(times, raw, color="black", linewidth=0.7, label="raw")
    ax_raw.plot(times, raw - zero_phase, color=MI_COLOUR, linewidth=1.0, label="removed component (raw - filtered)")
    ax_raw.set_title(f"(a) Raw lead {display_lead(lead)} with the component removed by the band-pass filter")
    ax_zero.plot(times, zero_phase, color=NON_MI_COLOUR, linewidth=0.7, label="zero-phase filtered (offline pipeline)")
    ax_zero.set_title("(b) Zero-phase band-pass output used by the research pipeline")
    for ax in (ax_raw, ax_zero):
        _ecg_axes(ax, y_major=0.5, y_minor=0.1)
        ax.set_ylabel("mV")
        ax.legend(loc="upper right", frameon=True, framealpha=0.9, fontsize=7)
    ax_zero.set_xlabel("Time (s)")
    window = (times >= 4.0) & (times <= 6.5)
    ax_zoom.plot(times[window], zero_phase[window], color=NON_MI_COLOUR, linewidth=1.2, label="zero-phase (offline)")
    ax_zoom.plot(
        times[window], causal[window], color=MI_COLOUR, linewidth=1.2, linestyle="--", label="causal (streaming)"
    )
    ax_zoom.set_title(
        f"(c) 4.0-6.5 s zoom: causal output delayed {qrs_delay_ms:.0f} ms at 10 Hz (group delay), ST/T content "
        f"reshaped (r = {lag_r:.3f})"
    )
    _ecg_axes(ax_zoom, y_major=0.5, y_minor=0.1)
    ax_zoom.xaxis.set_major_locator(MultipleLocator(0.2))
    ax_zoom.xaxis.set_minor_locator(MultipleLocator(0.04))
    ax_zoom.set(xlabel="Time (s)", ylabel="mV")
    ax_zoom.legend(loc="upper right", fontsize=7)
    band = f"Butterworth band-pass {filters.highpass_hz} Hz (order {filters.highpass_order}) to {filters.lowpass_hz} Hz"
    fig.suptitle(
        f"Raw versus filtered ECG: ecg_id {ecg_id}, lead {display_lead(lead)} (PTB-XL baseline-drift annotation)\n"
        f"{band} (order {filters.lowpass_order}), no notch filter; lead basSQI {quality[f'sqi__{lead}__bas_sqi']:.3f}, "
        f"SQI class {quality[f'sqi__{lead}__class']}",
        fontsize=10,
    )
    caption = (
        "Offline features use the zero-phase (forward-backward) filter, which has no time shift. A causal filter "
        "suitable for streaming delays and reshapes the waveform; Phase 3 quantifies its effect on ST amplitudes. "
        "r is the correlation between the causal and zero-phase outputs after 2 s at the best whole-sample lag "
        f"({lag} samples). "
        f"Seeded draw from {selection['pool_size']:,} eligible records ({POOL_RULES['baseline_drift']})."
    )
    details = {"selection": selection, "lead": lead, "causal_lag_samples": lag, "causal_lag_correlation": lag_r}
    details["causal_group_delay_10hz_ms"] = qrs_delay_ms
    return FigureOutput(fig, "Raw versus filtered ECG waveform", caption, details)


def _stacked_rows(ax, rows: list[tuple[str, pd.Series]]) -> dict:
    y = np.arange(len(rows))[::-1]
    summary = {}
    for yi, (name, classes) in zip(y, rows, strict=True):
        counts = classes.value_counts()
        total = int(counts.sum())
        left = 0.0
        for quality_class in SQI_ORDER:
            share = percent(int(counts.get(quality_class, 0)), total)
            if share > 0:
                ax.barh(yi, share, left=left, color=SQI_COLOURS[quality_class], height=0.75)
                left += share
        low = int(counts.get("poor", 0) + counts.get("unusable", 0))
        ax.text(101, yi, f"{percent(low, total):.1f}%", va="center", fontsize=6.5)
        summary[name] = {c: int(counts.get(c, 0)) for c in SQI_ORDER}
    ax.set_yticks(y, [name for name, _ in rows])
    ax.set_xlim(0, 114)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Records (%)   [right: % poor or unusable]")
    return summary


def fig_signal_quality(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    quality = data.quality
    records = data.records_with_quality()
    train = train_primary(records)
    lead = config.features.single_lead
    leads = [c.split("__")[1] for c in quality.columns if c.startswith("sqi__") and c.endswith("__class")]
    rows = [("record, pathway A (12-lead)", quality["sqi_record__A_class"])]
    rows.append((f"record, pathway B (lead {display_lead(lead)})", quality["sqi_record__B_class"]))
    rows += [(f"lead {display_lead(name)}", quality[f"sqi__{name}__class"]) for name in leads]

    fig = Figure(figsize=(12.5, 5.2), layout="constrained")
    axes = fig.subplots(1, 3, width_ratios=(1.15, 1, 1.15))
    overall = _stacked_rows(axes[0], rows)
    axes[0].set_title(f"(a) SQI class, all {len(quality):,} processed records")
    by_class_rows = []
    for pathway in ("A", "B"):
        for label in (0, 1):
            classes = train.loc[train["label"].eq(label), f"sqi_record__{pathway}_class"]
            by_class_rows.append((f"{pathway}: {CLASS_NAMES[label]}", classes))
    by_class = _stacked_rows(axes[1], by_class_rows)
    axes[1].set_title("(b) Record class by label (training, primary)")

    flag_rows = []
    for label in (0, 1):
        subset = train[train["label"].eq(label)]
        flags = subset[f"sqi__{lead}__flags"].fillna("").str.split("|").explode()
        failures = subset[f"sqi__{lead}__failures"].fillna("").str.split("|").explode()
        counts = pd.concat([flags, "failure: " + failures[failures.ne("")]]).loc[lambda s: s.ne("")].value_counts()
        flag_rows.append((label, len(subset), counts))
    names = sorted(set().union(*[set(counts.index) for _, _, counts in flag_rows]))
    y = np.arange(len(names))
    for offset, (label, total, counts) in zip((0.2, -0.2), flag_rows, strict=True):
        shares = [percent(int(counts.get(n, 0)), total) for n in names]
        colour = MI_COLOUR if label == 1 else NON_MI_COLOUR
        axes[2].barh(y[::-1] + offset, shares, height=0.4, color=colour, label=f"{CLASS_NAMES[label]} (n={total:,})")
    axes[2].set_yticks(y[::-1], [n.replace("_", " ") for n in names])
    axes[2].set_xlabel("Records with flag (%)")
    axes[2].set_title(f"(c) Lead {display_lead(lead)} flags by label (training)")
    axes[2].legend(loc="lower right", fontsize=7, frameon=False)
    fig.legend(
        handles=[Patch(color=SQI_COLOURS[c], label=c) for c in SQI_ORDER],
        loc="outside lower center",
        ncols=4,
        frameon=False,
        title="SQI class (lead: unusable = hard failure; good = no flag; acceptable = 1 flag; poor = 2 or more flags)",
    )
    fig.suptitle("Signal quality assessment (rule-based SQI; quality class is not a diagnostic statement)")
    exclusions = data.exclusion_manifest
    quality_exclusions = exclusions[exclusions["stage"].eq("signal_quality")]
    excluded = quality_exclusions.groupby(["pathway"]).size().to_dict()
    caption = (
        "A record is excluded only when its pathway record class is 'unusable' (A: at least "
        f"{config.quality.unusable_leads_for_record_exclusion} unusable leads; B: lead {display_lead(lead)} unusable). "
        f"Quality exclusions in this run: {excluded or 'none'}. Poor-quality records are retained with flags so that "
        "Phase 4 can decide, on training data only, how to treat them. Panel (b)-(c) compare classes to expose "
        "potential quality-related selection bias."
    )
    details = {"overall": overall, "train_primary_by_label": by_class, "quality_exclusions": excluded}
    details["lead_flags_train"] = {
        CLASS_NAMES[label]: {k: int(v) for k, v in counts.items()} for label, _, counts in flag_rows
    }
    return FigureOutput(fig, "Signal quality distribution", caption, details)
