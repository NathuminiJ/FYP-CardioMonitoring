"""Phase 3 signal-processing figures: filter response, ST filter effect, ST example and QRS/T delineation example."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from ml_engine.config import ProcessingConfig
from ml_engine.features.extractor import morphology_rows, prepare_record
from ml_engine.features.morphology import (
    QRS_SEARCH_AFTER_S,
    QRS_SEARCH_BEFORE_S,
    VELOCITY_LEADS,
    build_templates,
    lead_morphology,
    pr_baseline,
    pr_baseline_window,
    qrs_boundaries,
    spatial_velocity,
)
from ml_engine.features.rhythm import median_rr_s
from ml_engine.pipeline.figures.common import (
    CLASS_NAMES,
    MI_COLOUR,
    NON_MI_COLOUR,
    ConsistencyError,
    FigureData,
    FigureOutput,
    display_lead,
    select_representative,
    train_primary,
)
from ml_engine.pipeline.st_analysis import (
    REFERENCE,
    ST_CATEGORY_MV,
    ST_MEASURES,
    aligned_delineation,
    delta_statistics,
    filter_variants,
    variant_templates,
)
from ml_engine.preprocessing.filters import effective_cutoffs, frequency_response

ST_DIR = "st_filter_analysis"
GREEN = "#009E73"
PURPLE = "#CC79A7"


def close(a: object, b: object, tolerance: float = 1e-9) -> bool:
    """Equality for recomputed floats: NaN equals NaN, otherwise relative/absolute tolerance."""
    a_value = float("nan") if a is None or a is pd.NA else float(a)
    b_value = float("nan") if b is None or b is pd.NA else float(b)
    if math.isnan(a_value) or math.isnan(b_value):
        return math.isnan(a_value) and math.isnan(b_value)
    return math.isclose(a_value, b_value, rel_tol=tolerance, abs_tol=tolerance)


def variant_names(config: ProcessingConfig) -> dict[str, str]:
    names = list(filter_variants(config.filters))
    pipeline = next(n for n in names if n.endswith("_zero_phase_pipeline"))
    causal = next(n for n in names if n.endswith("_causal_streaming"))
    return {"reference": REFERENCE, "pipeline": pipeline, "causal": causal, "all": names}


def variant_label(name: str, config: ProcessingConfig) -> str:
    names = variant_names(config)
    hp = config.filters.highpass_hz
    labels = {
        REFERENCE: "0.05 Hz zero-phase\n(reference)",
        "lowpass_only_no_highpass": "low-pass only\n(no high-pass)",
        names["pipeline"]: f"{hp:g} Hz zero-phase\n(pipeline)",
        names["causal"]: f"{hp:g} Hz causal\n(streaming)",
    }
    if name in labels:
        return labels[name]
    return name.replace("hp", "").replace("_zero_phase", " Hz\nzero-phase")


def fig_filter_response(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    filters = config.filters
    response = frequency_response(filters, n_points=2048)
    cutoffs = effective_cutoffs(filters)
    frequency = response["frequency_hz"]
    nyquist = filters.fs_hz / 2
    fig = Figure(figsize=(12.5, 3.9), layout="constrained")
    axes = fig.subplots(1, 3)
    curves = (
        ("single_pass_db", MI_COLOUR, "causal single pass (streaming)"),
        ("zero_phase_db", NON_MI_COLOUR, "zero-phase forward-backward (offline)"),
    )
    for key, colour, name in curves:
        axes[0].plot(frequency, response[key], color=colour, label=name)
        axes[1].plot(frequency, response[key], color=colour, label=name)
    for ax in axes[:2]:
        ax.axhline(-3, color="black", linestyle=":", linewidth=0.8)
        ax.set(xlabel="Frequency (Hz)", ylabel="Magnitude (dB)")
    axes[0].axvline(filters.lowpass_hz, color="grey", linestyle="--", linewidth=0.8)
    axes[0].axvline(nyquist, color="black", linewidth=0.8)
    axes[0].text(nyquist - 0.5, -55, "Nyquist 50 Hz\n(= mains frequency)", ha="right", fontsize=7)
    axes[0].text(filters.lowpass_hz - 0.5, -45, f"{filters.lowpass_hz:g} Hz\nlow-pass", ha="right", fontsize=7)
    axes[0].set(xlim=(0, nyquist), ylim=(-60, 3), title="(a) Band-pass magnitude response")
    axes[0].legend(loc="lower left", fontsize=7, frameon=False)
    for cutoff, style, name in (
        (0.05, ":", "0.05 Hz"),
        (filters.highpass_hz, "--", f"{filters.highpass_hz:g} Hz"),
        (0.67, "-.", "0.67 Hz"),
    ):
        axes[1].axvline(cutoff, color="grey", linestyle=style, linewidth=0.8)
        axes[1].text(cutoff + 0.02, -38, name, rotation=90, fontsize=7, va="bottom")
    for key, colour in (("single_pass_db", MI_COLOUR), ("zero_phase_db", NON_MI_COLOUR)):
        corner = cutoffs[f"{key}_lower_3db_hz"]
        if corner is not None:
            axes[1].plot([corner], [-3], marker="o", color=colour, markersize=4)
    axes[1].set(xlim=(0, 2), ylim=(-40, 3), title="(b) Low-frequency detail (-3 dB corners marked)")
    positive = frequency > 0.1
    axes[2].plot(frequency[positive], response["group_delay_ms"][positive], color=MI_COLOUR)
    axes[2].set_xscale("log")
    axes[2].set(xlabel="Frequency (Hz, log scale)", ylabel="Group delay (ms)", xlim=(0.1, nyquist))
    axes[2].set_title("(c) Causal filter group delay (zero-phase: 0 ms)")
    fig.suptitle(
        f"ECG band-pass filter at {filters.fs_hz:g} Hz: Butterworth high-pass {filters.highpass_hz:g} Hz (order "
        f"{filters.highpass_order}) + low-pass {filters.lowpass_hz:g} Hz (order {filters.lowpass_order}); "
        "no notch filter"
    )
    at = {key: float(np.interp(45.0, frequency, response[key])) for key, _, _ in curves}
    delay = {f: float(np.interp(f, frequency, response["group_delay_ms"])) for f in (1.0, 10.0)}
    low, high = cutoffs["zero_phase_db_lower_3db_hz"], cutoffs["zero_phase_db_upper_3db_hz"]
    caption = (
        f"Attenuation at 45 Hz: {at['single_pass_db']:.1f} dB single pass, {at['zero_phase_db']:.1f} dB zero phase. "
        f"Causal group delay: {delay[1.0]:.0f} ms at 1 Hz and {delay[10.0]:.0f} ms at 10 Hz, so a causal filter shifts "
        "and distorts the low-frequency ST/T content; the zero-phase filter does not shift it but squares the "
        f"magnitude response (-3 dB corners {low:.2f}-{high:.1f} Hz). "
        "The 50 Hz mains frequency equals the Nyquist frequency of the 100 Hz data, so a notch filter is not applied."
    )
    details = {"effective_cutoffs_hz": cutoffs, "attenuation_45hz_db": at, "causal_group_delay_ms": delay}
    return FigureOutput(fig, "ECG filter frequency response", caption, details)


def _st_inputs(data: FigureData) -> tuple[pd.DataFrame, dict]:
    directory = data.layout.reports_dir / ST_DIR
    return data.table(directory / "st_filter_records.parquet"), data.json(directory / "st_filter_analysis.json")


def fig_st_filter_effect(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    table, summary = _st_inputs(data)
    names = variant_names(config)
    order = [
        n
        for n in ("lowpass_only_no_highpass", names["pipeline"], "hp0.67_zero_phase", "hp1_zero_phase", names["causal"])
        if n in summary["variants"]
    ]
    for variant in order:
        group = table[table["variant"].eq(variant)]
        for measure in ST_MEASURES:
            stored = summary["variants"][variant][measure]["all"]
            recomputed = delta_statistics(group, measure)
            if any(not close(recomputed[k], stored.get(k)) for k in recomputed):
                raise ConsistencyError(f"ST statistics for {variant}/{measure} differ from st_filter_analysis.json")

    fig = Figure(figsize=(12, 7.2), layout="constrained")
    axes = fig.subplots(2, 2)
    positions = np.arange(len(order))
    for column, measure in enumerate(ST_MEASURES):
        ax = axes[0, column]
        for offset, label in ((-0.18, 0), (0.18, 1)):
            values = []
            for variant in order:
                rows = table[table["variant"].eq(variant) & table["label"].eq(label)]
                values.append((rows[f"{measure}_mv"] - rows[f"ref_{measure}_mv"]).dropna().to_numpy())
            colour = MI_COLOUR if label == 1 else NON_MI_COLOUR
            ax.boxplot(
                values,
                positions=positions + offset,
                widths=0.3,
                whis=(5, 95),
                showfliers=False,
                patch_artist=True,
                boxprops={"facecolor": colour, "alpha": 0.55, "edgecolor": colour},
                medianprops={"color": "black"},
                whiskerprops={"color": colour},
                capprops={"color": colour},
            )
        for level in (-0.05, 0.05):
            ax.axhline(level, color="grey", linestyle=":", linewidth=0.8)
        ax.axhline(0, color="black", linewidth=0.6)
        ax.set_xticks(positions, [variant_label(v, config) for v in order], fontsize=7)
        point = "J point" if measure == "st_j0" else f"J+{config.features.st_offset_s * 1000:.0f} ms"
        ax.set_ylabel(f"Change in ST amplitude at {point} (mV)")
        ax.set_title(f"({'ab'[column]}) {point}: variant - 0.05 Hz reference")
        ax = axes[1, column]
        for offset, key, label in ((-0.18, "non_mi", 0), (0.18, "mi", 1)):
            shares = [100 * summary["variants"][v][measure][key]["category_change_fraction"] for v in order]
            colour = MI_COLOUR if label == 1 else NON_MI_COLOUR
            bars = ax.bar(positions + offset, shares, width=0.36, color=colour)
            for bar, share in zip(bars, shares, strict=True):
                ax.annotate(
                    f"{share:.1f}",
                    (bar.get_x() + bar.get_width() / 2, share),
                    xytext=(0, 2),
                    textcoords="offset points",
                    ha="center",
                    fontsize=6.5,
                )
        ax.set_xticks(positions, [variant_label(v, config) for v in order], fontsize=7)
        ax.set_ylabel("ST category changed (%)")
        ax.set_title(
            f"({'cd'[column]}) {point}: change of category (>= +{ST_CATEGORY_MV:g} / <= -{ST_CATEGORY_MV:g} mV)"
        )
    handles = [
        Patch(color=NON_MI_COLOUR, alpha=0.7, label=CLASS_NAMES[0]),
        Patch(color=MI_COLOUR, alpha=0.7, label=CLASS_NAMES[1]),
    ]
    fig.legend(handles=handles, loc="outside lower center", ncols=2, frameon=False)
    records = summary["records"]
    fig.suptitle(
        f"Effect of the high-pass filter on ST amplitudes ({records['analysed']:,} training records, "
        f"{records['analysed_mi']:,} MI-annotated; per-lead median-beat templates)"
    )
    pipeline_j60 = summary["variants"][names["pipeline"]]["st_j60"]["all"]
    causal_j60 = summary["variants"][names["causal"]]["st_j60"]["all"]
    caption = (
        "All variants are measured on the same reference QRS delineation (causal variant aligned by cross-correlation "
        f"lag). Boxes: interquartile range; whiskers: 5th-95th percentiles. Pipeline filter, J+60: median |change| "
        f"{pipeline_j60['median_abs_delta_mv']:.4f} mV, category change "
        f"{100 * pipeline_j60['category_change_fraction']:.1f}%. Causal streaming filter: "
        f"{causal_j60['median_abs_delta_mv']:.3f} mV and {100 * causal_j60['category_change_fraction']:.1f}%. "
        "Only training records were used (no validation or test data)."
    )
    details = {"variants": order, "statistics_verified_against_json": True, "records": records}
    return FigureOutput(fig, "ST-segment filter effect", caption, details)


ST_EXAMPLE_LEADS = ("V2", "II", "V3", "V4", "I", "V5", "V1", "V6")
DELINEATION_LEADS = ("II", "V2", "V5")


def _check(name: str, recomputed: float, stored: object) -> None:
    if not close(recomputed, stored):
        raise ConsistencyError(f"{name}: recomputed {recomputed!r} differs from the stored pipeline value {stored!r}")


def fig_st_example(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    table, _ = _st_inputs(data)
    names = variant_names(config)
    rule = "training MI-annotated record analysed in the ST filter experiment"
    ecg_id, selection = select_representative(
        table.loc[table["label"].eq(1), "ecg_id"], config.random_seed, "st_example", rule
    )
    data.raw_record(ecg_id)
    filename = data.records().set_index("ecg_id").loc[ecg_id, "filename_lr"]
    result = variant_templates(data.layout.paths.raw_dir, filename, ecg_id, config)
    if result.status != "ok":
        raise ConsistencyError(f"ECG {ecg_id} is in the ST table but variant_templates returned {result.status}")
    rows = table[table["ecg_id"].eq(ecg_id)]
    leads = [lead for lead in ST_EXAMPLE_LEADS if lead in set(rows["lead"])][:2]
    if not leads:
        raise ConsistencyError(f"ECG {ecg_id}: no displayable lead in the ST table")
    shown = [
        (REFERENCE, "black", "-"),
        (names["pipeline"], NON_MI_COLOUR, "-"),
        ("hp1_zero_phase", GREEN, "--"),
        (names["causal"], MI_COLOUR, "-."),
    ]
    shown = [item for item in shown if item[0] in result.templates]
    fs, features = result.record.fs_hz, config.features
    center = result.templates[REFERENCE].center
    fig = Figure(figsize=(12, 4.8), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, len(leads)))
    measured: dict = {}
    lags: dict = {}
    for ax, lead in zip(axes, leads, strict=True):
        index = result.record.leads.index(lead)
        measured[lead] = {}
        for variant, colour, style in shown:
            if variant == REFERENCE:
                delineation, lag = result.delineation, 0
                stored = rows[rows["lead"].eq(lead)].iloc[0]
                expected = {m: stored[f"ref_{m}_mv"] for m in ST_MEASURES}
            else:
                delineation, lag = aligned_delineation(result, variant)
                stored_rows = rows[rows["lead"].eq(lead) & rows["variant"].eq(variant)]
                if stored_rows.empty:
                    raise ConsistencyError(f"ECG {ecg_id} {lead} {variant}: missing from the ST table")
                expected = {m: stored_rows.iloc[0][f"{m}_mv"] for m in ST_MEASURES}
            template = result.templates[variant].templates[index]
            values, _ = lead_morphology(template, delineation, center, result.rr_s, fs, features)
            for measure in ST_MEASURES:
                _check(f"ECG {ecg_id} {lead} {variant} {measure}", values[f"{measure}_mv"], expected[measure])
            baseline = pr_baseline(template, delineation.onset, fs, features)
            time_ms = (np.arange(template.size) - center - lag) / fs * 1000.0
            ax.plot(
                time_ms,
                template - baseline,
                color=colour,
                linestyle=style,
                linewidth=1.3,
                label=variant_label(variant, config).replace("\n", " "),
            )
            j_ms = (delineation.offset - center - lag) / fs * 1000.0
            j60_ms = j_ms + features.st_offset_s * 1000.0
            ax.plot(
                [j_ms, j60_ms],
                [values["st_j0_mv"], values["st_j60_mv"]],
                linestyle="none",
                marker="o",
                markersize=4,
                color=colour,
            )
            measured[lead][variant] = {"st_j0_mv": values["st_j0_mv"], "st_j60_mv": values["st_j60_mv"]}
            lags[variant] = lag
        reference = result.delineation
        j_ms = (reference.offset - center) / fs * 1000.0
        for position, text in ((j_ms, "J"), (j_ms + features.st_offset_s * 1000.0, "J+60")):
            ax.axvline(position, color="grey", linestyle=":", linewidth=0.8)
            ax.text(position, 1.0, text, transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=7)
        window = pr_baseline_window(result.templates[REFERENCE].templates[index], reference.onset, fs, features)
        if window is not None:
            ax.axvspan(
                (window[0] - center) / fs * 1000.0, (window[1] - center) / fs * 1000.0, color="#DDDDDD", zorder=0
            )
        ax.axhline(0, color="black", linewidth=0.5)
        ax.set(
            xlabel="Time relative to R peak (ms)",
            ylabel="Amplitude relative to PR baseline (mV)",
            xlim=(-250, 550),
            title=f"Lead {display_lead(lead)} median beat",
        )
        ax.set_title(ax.get_title(), pad=13)  # leave room for the J / J+60 labels above the axes
    axes[0].legend(loc="upper right", fontsize=7, frameon=False)
    causal_lag = lags.get(names["causal"], 0)
    fig.suptitle(f"ST measurement under different high-pass filters: ECG {ecg_id} (training fold, MI-annotated)")
    caption = (
        "Median-beat templates of the same beats under each filter, each referenced to its own PR baseline (grey band: "
        f"reference PR window). The causal template is shifted back by its alignment lag ({causal_lag} samples = "
        f"{causal_lag * 1000 / fs:.0f} ms) for display. Dots mark the ST-J0 and ST-J60 values; every plotted value was "
        "recomputed from the raw record and matched the stored experiment table exactly. Randomly drawn (seeded) MI "
        "record; it illustrates the method and is not chosen to show a large effect."
    )
    details = {"selection": selection, "leads": leads, "measured_mv": measured, "alignment_lag_samples": lags}
    return FigureOutput(fig, "ST measurement example", caption, details)


def fig_delineation_example(data: FigureData, config: ProcessingConfig) -> FigureOutput:
    features = config.features
    records = train_primary(data.records_with_quality())
    info = data.delineation_info
    pool = records.merge(info, on="ecg_id", how="inner", validate="1:1")
    eligible = (
        pool["sqi_record__A_class"].eq("good") & pool["morph_A__status"].eq("ok") & pool["morph_A__qrs_status"].eq("ok")
    )
    for lead in DELINEATION_LEADS:
        eligible &= pool[f"morph_A__corr__{lead}"].ge(features.min_template_correlation)
    rule = (
        "training primary-cohort record, multi-lead SQI 'good', QRS delineated ('ok'), templates of II, V2 and V5 "
        f"reliable (r >= {features.min_template_correlation:g})"
    )
    ecg_id, selection = select_representative(
        pool.loc[eligible, "ecg_id"], config.random_seed, "delineation_example", rule
    )
    record = data.raw_record(ecg_id)
    prepared = prepare_record(record, config)
    fs, quality = record.fs_hz, config.quality
    rr_s = median_rr_s(prepared.consensus, fs, features, quality.rr_min_s, quality.rr_max_s)
    templates = build_templates(prepared.filtered, prepared.consensus, fs, features, prepared.usable)
    reliable = [i for i, lead in enumerate(record.leads) if templates.reliable[i]]
    velocity = [i for i in reliable if record.leads[i] in VELOCITY_LEADS]
    if len(velocity) < min(3, len(VELOCITY_LEADS)):
        velocity = reliable
    delineation = qrs_boundaries(templates.templates[velocity], templates.center, fs, features)

    row_a, _, _ = morphology_rows(prepared, config)
    stored = data.ml_ready("A_multilead").set_index("ecg_id").loc[ecg_id]
    compared = [key for key in row_a if key != "ecg_id" and key in stored.index]
    if "global__qrs_dur_ms" not in compared:
        raise ConsistencyError("pathway A ML-ready table lacks global__qrs_dur_ms")
    for key in compared:
        _check(f"ECG {ecg_id} {key}", row_a[key], stored[key])
    _check(
        f"ECG {ecg_id} QRS duration",
        (delineation.offset - delineation.onset) / fs * 1000.0,
        stored["global__qrs_dur_ms"],
    )

    center = templates.center
    time_ms = (np.arange(templates.templates.shape[1]) - center) / fs * 1000.0
    onset_ms, j_ms = (delineation.onset - center) / fs * 1000.0, (delineation.offset - center) / fs * 1000.0
    fig = Figure(figsize=(12, 7.6), layout="constrained")
    axes = fig.subplots(2, 2).ravel()
    smooth = spatial_velocity(templates.templates[velocity])
    axes[0].plot(time_ms, smooth, color="black", linewidth=1.2)
    axes[0].axhline(
        delineation.threshold,
        color=MI_COLOUR,
        linestyle="--",
        linewidth=0.9,
        label=f"threshold = {features.qrs_slope_fraction:g} x maximum",
    )
    search = ((-QRS_SEARCH_BEFORE_S * 1000.0), (QRS_SEARCH_AFTER_S * 1000.0))
    axes[0].axvspan(*search, color="#EEEEEE", zorder=0, label="QRS boundary search range")
    axes[0].set(ylabel="Spatial velocity (mV/sample)", title=f"(a) Spatial velocity of {len(velocity)} lead templates")
    axes[0].legend(loc="upper right", fontsize=7, frameon=False)
    markers = [(onset_ms, "QRS onset"), (j_ms, "J point"), (j_ms + features.st_offset_s * 1000.0, "J+60")]
    shown_values = {}
    for ax, lead in zip(axes[1:], DELINEATION_LEADS, strict=True):
        index = record.leads.index(lead)
        template = templates.templates[index]
        values, t_end = lead_morphology(template, delineation, center, rr_s, fs, features)
        baseline = pr_baseline(template, delineation.onset, fs, features)
        window = pr_baseline_window(template, delineation.onset, fs, features)
        ax.plot(time_ms, template - baseline, color=NON_MI_COLOUR, linewidth=1.3)
        ax.axhline(0, color="black", linewidth=0.5)
        if window is not None:
            ax.axvspan(
                time_ms[window[0]], time_ms[window[1] - 1], color="#DDDDDD", zorder=0, label="PR baseline window"
            )
        t_start = delineation.offset + int(round(features.t_search_start_s * fs))
        t_stop = delineation.offset + int(round(features.t_search_stop_s * fs))
        if math.isfinite(rr_s):
            t_stop = min(t_stop, delineation.offset + int(math.floor(features.t_search_rr_fraction * rr_s * fs)))
        t_stop = min(t_stop, template.size - 1)
        ax.axvspan(time_ms[t_start], time_ms[t_stop], color="#FFF2CC", zorder=0, label="T-wave search window")
        if math.isfinite(t_end):
            ax.axvline((t_end - center) / fs * 1000.0, color=PURPLE, linewidth=1.2, label="T end (tangent)")
        shown_values[lead] = {k: values[k] for k in ("st_j0_mv", "st_j60_mv", "t_amp_mv", "r_amp_mv")}
        ax.set(
            ylabel="Amplitude relative to PR baseline (mV)",
            title=f"({'bcd'[DELINEATION_LEADS.index(lead)]}) Lead {display_lead(lead)}: "
            f"ST-J0 {values['st_j0_mv']:+.3f} mV, T {values['t_amp_mv']:+.2f} mV",
        )
    for ax in axes:
        for position, text in markers:
            ax.axvline(position, color="grey", linestyle=":", linewidth=0.8)
            ax.text(position, 1.0, text, transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=7)
        ax.set(xlim=(-250, 550), xlabel="Time relative to R peak (ms)")
        ax.set_title(ax.get_title(), pad=13)  # leave room for the marker labels above the axes
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=3, frameon=False)
    qrs_ms = (delineation.offset - delineation.onset) / fs * 1000.0
    qt = stored.get("global__qt_ms", float("nan"))
    fig.suptitle(
        f"Automatic delineation on median beats: ECG {ecg_id} (training fold) - QRS {qrs_ms:.0f} ms, "
        f"QT {qt:.0f} ms, RR {rr_s * 1000:.0f} ms"
    )
    caption = (
        f"QRS onset and J point are where the smoothed spatial velocity crosses {features.qrs_slope_fraction:g} x its "
        "maximum (fraction selected on training records against the PTB-XL+ GE 12SL reference). Amplitudes are "
        "referenced to the flattest 30 ms window before QRS onset; T end is the tangent intercept after the T peak. "
        f"At {fs:g} Hz one sample is {1000 / fs:.0f} ms, which bounds interval precision. All {len(compared)} "
        "pathway A morphology values of this record were recomputed from the raw signal and matched the ML-ready table."
    )
    details = {
        "selection": selection,
        "qrs_ms": qrs_ms,
        "rr_ms": rr_s * 1000.0,
        "values_mv": shown_values,
        "verified_columns": len(compared),
    }
    return FigureOutput(fig, "QRS and T-wave delineation example", caption, details)
