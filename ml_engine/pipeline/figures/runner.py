"""Build every registered research figure, save PNG + SVG and write a provenance manifest per phase."""

from __future__ import annotations

import time
from collections.abc import Callable

import matplotlib

from ml_engine.config import ProcessingConfig
from ml_engine.pipeline.figures import phase2_cohort as cohort
from ml_engine.pipeline.figures import phase2_signals as signals
from ml_engine.pipeline.figures import phase3_features as features
from ml_engine.pipeline.figures import phase3_signal as processing
from ml_engine.pipeline.figures.common import (
    PNG_DPI,
    PRINCIPLES,
    STYLE,
    FigureData,
    FigureOutput,
    MissingSourceError,
    SkipFigure,
    save_figure,
)
from ml_engine.pipeline.io import git_commit, git_dirty, relative_to_project, utc_now, write_json
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import format_seconds, log
from ml_engine.ptbxl.records import RecordLoadError

FigureBuilder = Callable[[FigureData, ProcessingConfig], FigureOutput]

FIGURES: dict[str, tuple[tuple[str, FigureBuilder], ...]] = {
    "phase2": (
        ("fig01_class_distribution", cohort.fig_class_distribution),
        ("fig02_diagnostic_superclasses", cohort.fig_superclasses),
        ("fig03_age_distribution", cohort.fig_age),
        ("fig04_sex_distribution", cohort.fig_sex),
        ("fig05_missing_metadata", cohort.fig_missing_metadata),
        ("fig06_official_folds", cohort.fig_folds),
        ("fig07_representative_normal_ecg", signals.fig_normal_ecg),
        ("fig08_representative_mi_ecg", signals.fig_mi_ecg),
        ("fig09_representative_noisy_ecg", signals.fig_noisy_ecg),
        ("fig10_raw_vs_filtered_ecg", signals.fig_raw_vs_filtered),
        ("fig11_signal_quality", signals.fig_signal_quality),
        ("fig12_recordings_per_patient", cohort.fig_records_per_patient),
    ),
    "phase3": (
        ("fig01_filter_response", processing.fig_filter_response),
        ("fig02_st_filter_effect", processing.fig_st_filter_effect),
        ("fig03_st_measurement_example", processing.fig_st_example),
        ("fig04_delineation_example", processing.fig_delineation_example),
        ("fig05_delineation_agreement", features.fig_bland_altman),
        ("fig06_feature_missingness", features.fig_missingness),
        ("fig07_single_lead_feature_distributions", features.fig_feature_distributions),
        ("fig08_single_lead_feature_correlation", features.fig_correlation),
        ("fig09_lead_ii_signal_quality", features.fig_lead_quality),
    ),
}
PHASES = tuple(FIGURES)
SUFFIXES = (".png", ".svg")


def _skip_reason(exc: Exception) -> str:
    if isinstance(exc, MissingSourceError):
        return f"source not available in this run: {relative_to_project(exc.path)}"
    return str(exc)


def run_phase(layout: RunLayout, config: ProcessingConfig, data: FigureData, phase: str) -> dict:
    directory = layout.figures_dir(phase)
    directory.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    built, skipped, selections = [], [], {}
    registry = FIGURES[phase]
    for position, (stem, builder) in enumerate(registry, start=1):
        data.begin()
        tick = time.perf_counter()
        try:
            output = builder(data, config)
        except (SkipFigure, MissingSourceError, RecordLoadError) as exc:
            reason = _skip_reason(exc)
            stale = [directory / f"{stem}{suffix}" for suffix in SUFFIXES if (directory / f"{stem}{suffix}").exists()]
            for path in stale:  # never leave an output from an earlier run that this manifest does not describe
                path.unlink()
            skipped.append({"figure": stem, "reason": reason, "removed_stale_files": [p.name for p in stale]})
            log(f"[figures] {phase} {position}/{len(registry)} {stem}: skipped ({reason})")
            continue
        files = save_figure(output.figure, directory, stem)
        details = dict(output.details)
        selection = details.pop("selection", None)
        if selection is not None:
            selections[stem] = selection
        seconds = time.perf_counter() - tick
        built.append(
            {
                "figure": stem,
                "title": output.title,
                "caption": output.caption,
                "files": [{**entry, "path": relative_to_project(entry["path"])} for entry in files],
                "sources": data.sources(),
                "details": details,
                "seconds": round(seconds, 2),
            }
        )
        log(f"[figures] {phase} {position}/{len(registry)} {stem}: saved in {format_seconds(seconds)}")
    common = {"generated_at": utc_now(), "phase": phase, "subset": layout.subset, "git_commit": git_commit()}
    write_json(
        directory / "representative_records.json",
        {
            **common,
            "selection_method": "numpy default_rng([random_seed, stream]) draw from a pool sorted by ecg_id",
            "random_seed": config.random_seed,
            "records": selections,
        },
    )
    manifest = {
        **common,
        "git_dirty": git_dirty(),
        "principles": list(PRINCIPLES),
        "formats": {"png_dpi": PNG_DPI, "vector": "svg"},
        "figure_count": len(built),
        "figures": built,
        "skipped": skipped,
        "seconds": round(time.perf_counter() - started, 2),
    }
    write_json(directory / "figure_manifest.json", manifest)
    log(f"[figures] {phase}: {len(built)} saved, {len(skipped)} skipped -> {relative_to_project(directory)}")
    return manifest


def run_figures(layout: RunLayout, config: ProcessingConfig, phases: tuple[str, ...] = PHASES) -> dict:
    unknown = sorted(set(phases) - set(FIGURES))
    if unknown:
        raise ValueError(f"unknown figure phase(s): {unknown}; choose from {list(FIGURES)}")
    data = FigureData(layout)
    with matplotlib.rc_context(STYLE):
        return {phase: run_phase(layout, config, data, phase) for phase in phases}
