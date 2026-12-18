"""Command-line interface of the PTB-XL processing pipeline.

Examples (from the project root, using the project virtual environment)::

    python -m ml_engine.pipeline validate              # dataset validation (metadata + every WFDB record)
    python -m ml_engine.pipeline labels                # MI labels, cohorts and the label-mapping report
    python -m ml_engine.pipeline splits                # patient-level partitions from the official folds
    python -m ml_engine.pipeline extract --subset smoke --stage all
    python -m ml_engine.pipeline extract --subset full --stage baseline   # resumable; re-run to continue
    python -m ml_engine.pipeline status --subset full
    python -m ml_engine.pipeline assemble --subset full
    python -m ml_engine.pipeline validate-features --subset full
    python -m ml_engine.pipeline all --subset smoke    # every step above in order

Extraction resumes by default: completed chunks are kept in a cache keyed by the processing configuration, so an
interrupted run continues where it stopped and changed parameters never mix with old results. ``--fresh`` deletes
the cache of the selected stage(s) first.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from ml_engine.config import DataPaths, ProcessingConfig
from ml_engine.features.registry import STAGE_BASELINE, STAGE_MORPHOLOGY
from ml_engine.pipeline.layout import FULL, SUBSETS, RunLayout
from ml_engine.pipeline.parallel import bounded_workers, format_seconds, log

EXIT_VALIDATION_FAILED = 2


def _stages(choice: str) -> tuple[str, ...]:
    return (STAGE_BASELINE, STAGE_MORPHOLOGY) if choice == "all" else (choice,)


def cmd_validate(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.stages import run_validate

    report = run_validate(layout, config, bounded_workers(args.workers))
    return 0 if report["status"] == "pass" else EXIT_VALIDATION_FAILED


def cmd_labels(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.stages import run_labels

    run_labels(layout, config)
    return 0


def cmd_splits(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.stages import run_splits

    run_splits(layout, config)
    return 0


def cmd_extract(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.runner import plan_stage, run_stage
    from ml_engine.pipeline.stages import records_for_subset

    records = records_for_subset(layout, config)
    for stage in _stages(args.stage):
        plan = plan_stage(layout, config, stage, records, chunk_size=args.chunk_size, fresh=args.fresh)
        run_stage(layout, config, plan, bounded_workers(args.workers))
    return 0


def cmd_status(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.runner import plan_stage, stage_status
    from ml_engine.pipeline.stages import records_for_subset

    records = records_for_subset(layout, config)
    for stage in (STAGE_BASELINE, STAGE_MORPHOLOGY):
        status = stage_status(plan_stage(layout, config, stage, records))
        state = "complete" if status["complete"] else "incomplete"
        log(
            f"[status:{layout.subset}] {stage:<10} {state:<10} chunks {status['chunks_done']}/{status['n_chunks']} "
            f"records {status['records_done']}/{status['n_records']} failures {status['failures']} "
            f"(cache {status['cache_key']})"
        )
    return 0


def cmd_assemble(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.assemble import run_assemble

    run_assemble(layout, config)
    return 0


def cmd_validate_features(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.feature_qa import run_validate_features

    report = run_validate_features(layout, config)
    return EXIT_VALIDATION_FAILED if report["status"] == "fail" else 0


def cmd_figures(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.figures import run_figures

    run_figures(layout, config, phases=tuple(args.phase))
    return 0


def cmd_st_analysis(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.st_analysis import run_st_analysis

    run_st_analysis(layout, config, n_per_class=args.n_per_class, workers=bounded_workers(args.workers))
    return 0


def cmd_delineation(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.delineation_validation import run_delineation_validation

    run_delineation_validation(layout, config, n_records=args.n_records, workers=bounded_workers(args.workers))
    return 0


def cmd_rpeak_polarity(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.rpeak_polarity import run_rpeak_polarity

    run_rpeak_polarity(layout, config, n_per_class=args.n_per_class, workers=bounded_workers(args.workers))
    return 0


def cmd_summary(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    from ml_engine.pipeline.report import run_report

    run_report(layout, config)
    return 0


def cmd_all(layout: RunLayout, config: ProcessingConfig, args: argparse.Namespace) -> int:
    """Validation, labels, splits, extraction, assembly and feature QA (figures and reports run separately)."""
    dataset_validation = layout.validation_dir / "dataset_validation.json"
    if args.revalidate or not dataset_validation.exists():
        if cmd_validate(layout, config, args):
            log("[all] dataset validation reported errors; stopping")
            return EXIT_VALIDATION_FAILED
    else:
        log(f"[all] reusing dataset validation {dataset_validation.name} (use --revalidate to repeat it)")
    for step in (cmd_labels, cmd_splits, cmd_extract, cmd_assemble, cmd_validate_features):
        code = step(layout, config, args)
        if code:
            return code
    return 0


COMMANDS = {
    "validate": (cmd_validate, "validate metadata and every WFDB record (checksums, shape, units, values)"),
    "labels": (cmd_labels, "derive MI labels and cohorts; write the label manifest and label-mapping report"),
    "splits": (cmd_splits, "assign patient-level partitions from the official folds and verify separation"),
    "extract": (cmd_extract, "signal quality + feature extraction (resumable, cached, bounded parallelism)"),
    "status": (cmd_status, "show extraction progress for a subset"),
    "assemble": (cmd_assemble, "build ML-ready tables, schemas, exclusion manifest and provenance metadata"),
    "validate-features": (cmd_validate_features, "automated quality validation of the ML-ready tables"),
    "figures": (cmd_figures, "generate the Phase 2 (EDA) and Phase 3 (preprocessing/features) figures"),
    "st-analysis": (cmd_st_analysis, "filter-effect experiment on ST-segment deviation (training folds only)"),
    "delineation-validation": (
        cmd_delineation,
        "compare QRS/QT/HR/ST delineation with PTB-XL+ 12SL (calibrate on training, report on fold 9)",
    ),
    "rpeak-polarity": (
        cmd_rpeak_polarity,
        "compare R-peak polarity strategies against the PTB-XL+ 12SL ventricular rate (training folds only)",
    ),
    "summary": (cmd_summary, "write the research summary and metrics JSON files"),
    "all": (cmd_all, "validate, labels, splits, extract, assemble and validate-features in order"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m ml_engine.pipeline", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, (_, help_text) in COMMANDS.items():
        command = sub.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--subset", choices=SUBSETS, default=FULL, help="records to process (default: full)")
        command.add_argument("--workers", type=int, default=None, help="worker processes (default: min(4, cpu-2))")
        if name in ("extract", "all"):
            command.add_argument(
                "--stage", choices=(STAGE_BASELINE, STAGE_MORPHOLOGY, "all"), default="all", help="extraction stage"
            )
            command.add_argument("--chunk-size", type=int, default=None, help="records per cached chunk")
            command.add_argument("--fresh", action="store_true", help="discard cached chunks of the stage(s) first")
        if name == "all":
            command.add_argument("--revalidate", action="store_true", help="repeat dataset validation")
        if name == "figures":
            command.add_argument(
                "--phase", nargs="+", choices=("phase2", "phase3"), default=["phase2", "phase3"], help="figure set"
            )
        if name == "st-analysis":
            command.add_argument("--n-per-class", type=int, default=300, help="training records per class")
        if name == "rpeak-polarity":
            command.add_argument("--n-per-class", type=int, default=750, help="training records per class")
        if name == "delineation-validation":
            command.add_argument("--n-records", type=int, default=1000, help="training records for calibration")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layout = RunLayout(DataPaths.resolve(), subset=args.subset)
    config = ProcessingConfig()
    if not layout.paths.raw_dir.exists():
        log(f"PTB-XL not found at {layout.paths.raw_dir}. Download it or set CARDIOMON_PTBXL_DIR.")
        return 1
    started = time.perf_counter()
    log(f"[{args.command}] subset={layout.subset} config={config.stage_hash()} output={layout.run_dir.name}")
    handler, _ = COMMANDS[args.command]
    code = handler(layout, config, args)
    log(f"[{args.command}] finished in {format_seconds(time.perf_counter() - started)} (exit {code})")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except json.JSONDecodeError as exc:
        log(f"corrupt JSON file: {exc}")
        sys.exit(1)
