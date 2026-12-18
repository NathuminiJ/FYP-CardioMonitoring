"""Markdown rendering of the Phase 2/3 research summary from the JSON summaries and stored evaluation outputs."""

from __future__ import annotations

import os
from pathlib import Path

from ml_engine.config import ProcessingConfig
from ml_engine.features.registry import PATHWAY_A, PATHWAY_B, PATHWAYS
from ml_engine.pipeline.io import read_json, relative_to_project
from ml_engine.pipeline.layout import RunLayout

PATHWAY_TITLES = {PATHWAY_A: "A: clinical 12-lead benchmark", PATHWAY_B: "B: single-lead, wearable-compatible"}


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines + [""]


def _pct(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{100 * value:.{digits}f}%"


def _dataset(d: dict) -> list[str]:
    v, integrity = d["validation"], d["validation"]["integrity"]
    props = {
        k: ", ".join(str(x) for x in v) if isinstance(v, list) else v
        for k, v in integrity["verified_properties_of_passed_records"].items()
    }
    lines = ["## 1. Dataset validation", ""]
    lines += _table(
        ["Check", "Result"],
        [
            ["Dataset", f"{d['dataset']['name']} {d['dataset']['version']} (DOI {d['dataset']['doi']})"],
            ["Records in database / unique ECG IDs", f"{v['records_in_database']:,} / {v['unique_ecg_ids']:,}"],
            ["Unique patients", f"{v['unique_patients']:,}"],
            [
                "Record files (100 Hz) on disk / missing",
                f"{v['record_files_on_disk_records100']:,} / {v['database_rows_without_record_files']}",
            ],
            ["Records passing signal integrity checks", f"{integrity['passed']:,} of {integrity['records_checked']:,}"],
            [
                "Records with invalid or non-finite samples",
                f"{integrity['records_with_invalid_samples']} / {integrity['records_with_nonfinite_samples']}",
            ],
            ["Records with metadata errors", v["records_with_metadata_errors"]],
            [
                "Verified recording format",
                f"{props['sampling_frequency_hz']} Hz, {props['samples_per_record']} samples, "
                f"{props['duration_s']} s, {props['leads_per_record']} leads, {props['units']}",
            ],
            ["Lead order", props["lead_order"]],
            [
                "Acquisition",
                f"{d['acquisition']['devices']} device types, {d['acquisition']['sites']} sites; "
                f"{_pct(d['acquisition']['validated_by_human_fraction'])} of reports human-validated",
            ],
        ],
    )
    return lines


def _labels(d: dict) -> list[str]:
    labels, cohorts = d["labels"], d["cohorts_before_signal_quality"]
    lines = ["## 2. Labels and cohorts", "", "Definitions (from the label mapping):", ""]
    lines += [f"- **{key}**: {text}" for key, text in labels["definitions"].items()] + [""]
    rows = [
        [name, f"{labels[key]['positive']:,}", f"{labels[key]['negative']:,}", f"{labels[key]['unassigned']:,}"]
        for name, key in (
            ("Primary (MI likelihood >= 50)", "label_mi_primary"),
            ("Any MI statement", "label_mi_any"),
            ("Strict (MI likelihood 100)", "label_mi_strict"),
        )
    ]
    lines += _table(["Label variant (all 21,799 records)", "MI", "Non-MI", "Unassigned"], rows)
    rows = []
    for name, cohort in cohorts.items():
        reasons = "; ".join(f"{k} {n['records']:,}" for k, n in cohort["excluded_by_first_reason"].items())
        rows.append(
            [
                name,
                f"{cohort['eligible_records']:,}",
                f"{cohort['eligible_patients']:,}",
                f"{cohort['positive_mi']:,}",
                f"{cohort['negative']:,}",
                reasons,
            ]
        )
    lines += _table(["Cohort", "Records", "Patients", "MI", "Non-MI", "Excluded (first reason)"], rows)
    neg = labels["negative_subtypes"]
    lines += [
        f"Non-MI records are not all healthy: {neg['normal_only']:,} normal-only, {neg['normal_with_other']:,} "
        f"normal with other statements and {neg['other_abnormal']:,} with other abnormalities.",
        "",
    ]
    return lines


def _partitions(d: dict) -> list[str]:
    lines = ["## 3. Patient-level partitions (official PTB-XL folds)", ""]
    rows = []
    for part, counts in d["primary_cohort_by_partition"].items():
        info = d["partitions"][part]
        rows.append(
            [
                part,
                ", ".join(str(f) for f in info["folds"]),
                f"{info['records_all']:,}",
                f"{info['patients_all']:,}",
                f"{counts['records']:,}",
                f"{counts['patients']:,}",
                f"{counts['mi']:,}",
                f"{counts['non_mi']:,}",
                _pct(counts["mi_fraction"]),
            ]
        )
    lines += _table(
        [
            "Partition",
            "Folds",
            "All records",
            "All patients",
            "Primary records",
            "Primary patients",
            "MI",
            "Non-MI",
            "MI share",
        ],
        rows,
    )
    overlap = d["patient_separation"]["all_records"]["patients_in_multiple_partitions"]
    rpp = d["recordings_per_patient"]
    lines += [
        f"Patients appearing in more than one partition: **{overlap}**. "
        f"{rpp['patients_with_multiple_records']:,} patients have several recordings "
        f"({rpp['records_from_patients_with_multiple_records']:,} records), so every split and cross-validation "
        "fold is grouped by patient. Fold 10 is reserved for the final Phase 4 test.",
        "",
    ]
    demo = d["demographics"]
    rows = [
        [
            name,
            f"{demo['age_years_primary_by_class'][key]['median']:.0f} "
            f"({demo['age_years_primary_by_class'][key]['q1']:.0f}-{demo['age_years_primary_by_class'][key]['q3']:.0f})",
            ", ".join(f"{s} {n:,}" for s, n in sorted(demo["sex_primary_by_class"][key].items())),
        ]
        for name, key in (("MI-annotated", "mi"), ("Non-MI", "non_mi"))
    ]
    lines += _table(["Primary cohort (all partitions)", "Age, median (IQR), years", "Sex (records)"], rows)
    lines += [f"Cleaning: {demo['cleaning_rules']}.", ""]
    return lines


def _quality(q: dict) -> list[str]:
    lines = ["## 4. Signal quality", "", f"Method `{q['method']}`. {q['policy']}", ""]
    rows = [
        [
            f"Pathway {p[0]}",
            *(f"{q['record_class_all_records'][p].get(c, 0):,}" for c in ("good", "acceptable", "poor", "unusable")),
        ]
        for p in PATHWAYS
    ]
    lines += _table(["Record class (all records)", "Good", "Acceptable", "Poor", "Unusable"], rows)
    lead = q["single_lead"]
    flags = q["single_lead_flag_pct_train_primary_by_label"]
    names = sorted(set(flags["mi"]) | set(flags["non_mi"]))
    rows = [[name, f"{flags['mi'].get(name, 0.0):.2f}%", f"{flags['non_mi'].get(name, 0.0):.2f}%"] for name in names]
    lines += [f"Lead {lead} soft flags, training folds, primary cohort:", ""]
    lines += _table(["Flag", "MI-annotated", "Non-MI"], rows)
    hf = q["hf_ratio_all_leads"]
    lines += [
        f"Signal-stage exclusions: **{q['signal_stage_exclusions']['records']}**. The 40-50 Hz power ratio is "
        f"nearly inert on the band-limited 100 Hz recordings (p99 {hf['p99']:.3f}, max {hf['max']:.3f}; "
        f"{hf['lead_recordings_above_threshold']} of {hf['lead_recordings']:,} lead recordings above "
        f"{hf['threshold']}); it is kept for the wearable stream.",
        "",
    ]
    return lines


def _features(f: dict) -> list[str]:
    lines = [
        "## 5. Features",
        "",
        f"Feature extraction {f['versions']['feature_extraction_version']}: "
        f"{f['extraction']['records_processed']:,} records processed, "
        f"{f['extraction']['records_with_processing_failure']} failures "
        f"(record success rate {_pct(f['extraction']['record_success_rate'], 2)}).",
        "",
    ]
    rows = []
    for pathway in PATHWAYS:
        p = f["pathways"][pathway]
        qa = p["quality_assurance"]
        rows.append(
            [
                PATHWAY_TITLES[pathway],
                p["feature_count"],
                f"{p['ml_ready_rows']:,}",
                _pct(p["feature_cells_available_fraction"]),
                f"{p['records_with_all_features']:,}",
                f"{qa['n_pass']} pass / {qa['n_warn']} warn / {qa['n_fail']} fail",
            ]
        )
    lines += _table(["Pathway", "Features", "ML-ready rows", "Cells available", "Complete rows", "QA checks"], rows)
    for pathway in PATHWAYS:
        for warning in f["pathways"][pathway]["quality_assurance"]["warnings"]:
            detail = ", ".join(f"{k} {v}" for k, v in warning.items() if k not in ("check", "status"))
            lines.append(f"- Pathway {pathway[0]} warning `{warning['check']}`: {detail}")
    gaps = f["pathways"][PATHWAY_B]["training_missingness"]["largest_mi_minus_non_mi_missing_gap"]
    lines += [
        "",
        "Largest class differences in missing values (pathway B, training folds): "
        + "; ".join(f"`{k}` MI {_pct(v['mi'])} vs non-MI {_pct(v['non_mi'])}" for k, v in gaps.items())
        + ". Missingness is informative and must be handled inside cross-validation in Phase 4.",
        "",
    ]
    return lines


def _validation(layout: RunLayout) -> list[str]:
    lines = ["## 6. Method validation (training and validation folds only)", ""]
    polarity = layout.metrics_dir() / "rpeak_polarity_evaluation.json"
    if polarity.exists():
        r = read_json(polarity)
        res = r["results_pct_of_lead_recordings"]
        lines += [
            f"R-peak polarity ({r['protocol']['n_records']:,} training records, "
            f"{r['protocol']['n_lead_recordings']:,} lead recordings, PTB-XL+ 12SL heart rate as reference): "
            f"beat-count failures {res['as_is']['count_fail']}% as-is vs "
            f"{res['dominant_deflection']['count_fail']}% with the adopted dominant-deflection rule.",
            "",
        ]
    delineation = layout.metrics_dir() / "delineation_validation_summary.json"
    if delineation.exists():
        d = read_json(delineation)
        agreement = d["agreement"]["validation"][f"{d['selected_qrs_slope_fraction']:g}"]
        rows = [
            [
                k,
                a["n_paired"],
                _pct(a["coverage"]),
                f"{a['bias']:+.{dp}f}",
                f"{a['mae']:.{dp}f}",
                f"{a['pearson_r']:.3f}",
            ]
            for k, a in agreement.items()
            if isinstance(a, dict) and "bias" in a
            for dp in [3 if k.endswith("_mv") else 1]
        ]
        lines += [
            "Agreement with the PTB-XL+ GE 12SL measurements on fold 9 (units as in the measure name; 12SL is an "
            "algorithmic reference from 500 Hz signals, not ground truth):",
            "",
        ]
        lines += _table(["Measure", "Paired", "Coverage", "Bias", "MAE", "Pearson r"], rows)
    st = layout.metrics_dir() / "st_filter_analysis.json"
    if st.exists():
        s = read_json(st)
        failed = ", ".join(f"{k} {n}" for k, n in s["records"]["status_counts"].items() if k != "ok")
        rows = [
            [
                name,
                _pct(v["st_j0"]["mi"]["category_change_fraction"]),
                _pct(v["st_j0"]["non_mi"]["category_change_fraction"]),
                f"{v['st_j0']['all']['p95_abs_delta_mv']:.3f}",
            ]
            for name, v in s["variants"].items()
        ]
        lines += [
            f"ST-level sensitivity to filtering ({s['records']['analysed']} of {s['records']['selected']} "
            f"training records analysed; {failed}), relative to a 0.05 Hz "
            "zero-phase reference:",
            "",
        ]
        lines += _table(["Filter variant", "ST-J0 category change, MI", "Non-MI", "p95 abs change (mV)"], rows)
    return lines


def _performance(p: dict) -> list[str]:
    lines = ["## 7. Processing performance", ""]
    rows = [
        [
            name,
            f"{s['wall_seconds']:.0f} s",
            ", ".join(map(str, s["workers"])),
            f"{s['records']:,}",
            s["records_per_second"],
            f"{s['record_seconds_mean'] * 1000:.0f} ms",
        ]
        for name, s in p["feature_extraction_stages"].items()
    ]
    lines += _table(["Stage", "Wall time", "Workers", "Records", "Records/s", "Mean per record (worker)"], rows)
    machine = p["machine"]
    lines += [
        f"Total extraction wall time {p['feature_extraction_wall_seconds']:.0f} s on {machine['platform']} "
        f"({machine['logical_cpus']} logical CPUs), Python {machine['python']}.",
        "",
    ]
    return lines


def _figures(layout: RunLayout, target: Path) -> list[str]:
    lines = ["## 8. Figures", ""]
    for phase in ("phase2", "phase3"):
        manifest_path = layout.figures_dir(phase) / "figure_manifest.json"
        if not manifest_path.exists():
            continue
        for figure in read_json(manifest_path)["figures"]:
            png = next(f["path"] for f in figure["files"] if f["path"].endswith(".png"))
            link = os.path.relpath(png, relative_to_project(target.parent))
            lines.append(f"- {phase} `{figure['figure']}`: [{figure['title']}]({link})")
    return lines + [""]


def render_summary(layout: RunLayout, config: ProcessingConfig, summaries: dict) -> Path:
    target = layout.metrics_dir().parent / "phase2_phase3_research_summary.md"
    d = summaries["dataset"]
    filt = config.filters
    lines = [
        "# Phase 2-3 research summary: PTB-XL validation, labels, preprocessing and features",
        "",
        f"Generated by `python -m ml_engine.pipeline summary --subset {layout.subset}` at {d['generated_at']} "
        f"(git `{(d['git_commit'] or 'unknown')[:10]}`, uncommitted changes: {d['git_dirty']}). Every number below is "
        "computed from the processed outputs; see the JSON files in `results/metrics/`.",
        "",
        f"> **Scope.** {d['scope']} PTB-XL MI classification is a research proxy for one monitoring component, not a "
        "model of post-discharge ACS deterioration. National Hospital Kandy data is not included.",
        "",
        *_dataset(d),
        *_labels(d),
        *_partitions(d),
        *_quality(summaries["quality"]),
        f"Preprocessing: Butterworth high-pass {filt.highpass_hz} Hz (order {filt.highpass_order}) and low-pass "
        f"{filt.lowpass_hz} Hz (order {filt.lowpass_order}), zero phase offline; no notch filter because 50 Hz "
        "equals the Nyquist frequency of the 100 Hz data. Raw recordings are never modified.",
        "",
        *_features(summaries["features"]),
        *_validation(layout),
        *_performance(summaries["performance"]),
        *_figures(layout, target),
        "## 9. Limitations",
        "",
        "See `documentation/requirements/research-limitations.md`. In brief: diagnostic annotations are not outcomes; "
        "100 Hz limits timing precision to about 10 ms; 10-second records do not support clinical HRV; lead II is a "
        "provisional proxy for the AD8232 electrode placement; quality and missingness differ by class.",
        "",
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
