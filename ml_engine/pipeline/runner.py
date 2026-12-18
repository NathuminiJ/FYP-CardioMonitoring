"""Resumable, chunked and bounded-parallel feature extraction.

Records are processed in fixed chunks. Each chunk is written atomically (temporary file + rename) and a
``.done.json`` marker is written last, so an interrupted run never leaves a half-written chunk that looks complete.
Re-running the same command skips completed chunks (resume). The cache directory name contains a hash of every
parameter that affects the output, so changing a parameter starts a new cache instead of mixing results.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import warnings
from collections import Counter
from concurrent.futures import as_completed
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ml_engine.config import DATASET_VERSION, MORPHOLOGY_ONLY_FEATURE_FIELDS, ProcessingConfig
from ml_engine.features.extractor import FAILURE_COLUMNS, TABLES_BY_STAGE, extract_record
from ml_engine.features.registry import STAGE_BASELINE, STAGE_CODE_VERSIONS, STAGES
from ml_engine.pipeline.io import read_json, utc_now, write_json
from ml_engine.pipeline.layout import RunLayout
from ml_engine.pipeline.parallel import Progress, format_seconds, log, make_pool

DEFAULT_CHUNK_SIZE = 250
EXIT_INTERRUPTED = 130


class CachePlanMismatch(RuntimeError):
    """The cached plan was built for a different record list or chunk size."""


def stage_cache_key(config: ProcessingConfig, stage: str) -> str:
    """Hash of everything that determines the stage output (configuration, code versions, dataset version).

    The baseline key ignores morphology-only feature parameters, so recalibrating delineation re-runs only the
    morphology stage.
    """
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    sections = config.to_dict()
    selected = {key: sections[key] for key in ("filters", "quality", "rpeaks", "features")}
    if stage == STAGE_BASELINE:
        selected["features"] = {
            key: value for key, value in selected["features"].items() if key not in MORPHOLOGY_ONLY_FEATURE_FIELDS
        }
    payload = {
        "stage": stage,
        "config": selected,
        "pipeline_version": config.pipeline_version,
        "feature_extraction_version": STAGE_CODE_VERSIONS[stage],
        "dataset_version": DATASET_VERSION,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class StagePlan:
    stage: str
    cache_dir: Path
    chunks: tuple[tuple[tuple[int, str], ...], ...]

    def chunk_name(self, index: int) -> str:
        return f"chunk_{index:05d}"

    def done_marker(self, index: int) -> Path:
        return self.cache_dir / f"{self.chunk_name(index)}.done.json"

    def is_done(self, index: int) -> bool:
        return self.done_marker(index).exists()

    @property
    def n_records(self) -> int:
        return sum(len(chunk) for chunk in self.chunks)


def _ids_digest(records: pd.DataFrame) -> str:
    text = ",".join(str(int(v)) for v in records["ecg_id"])
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def plan_stage(
    layout: RunLayout,
    config: ProcessingConfig,
    stage: str,
    records: pd.DataFrame,
    chunk_size: int | None = None,
    fresh: bool = False,
) -> StagePlan:
    """Create (or reuse) the chunk plan for ``stage``. Raises if an existing plan does not match the records.

    ``chunk_size=None`` reuses the chunk size of an existing plan (or :data:`DEFAULT_CHUNK_SIZE` for a new one).
    """
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    if records["ecg_id"].duplicated().any():
        raise ValueError("record list contains duplicate ecg_id values")
    records = records.sort_values("ecg_id").reset_index(drop=True)
    cache_dir = layout.cache_dir / f"{stage}-{stage_cache_key(config, stage)}"
    plan_file = cache_dir / "plan.json"
    digest = _ids_digest(records)
    if fresh and cache_dir.exists():
        for path in cache_dir.glob("chunk_*"):
            path.unlink()
        plan_file.unlink(missing_ok=True)
        (cache_dir / "runs.jsonl").unlink(missing_ok=True)
    if chunk_size is None:
        chunk_size = read_json(plan_file)["chunk_size"] if plan_file.exists() else DEFAULT_CHUNK_SIZE
    if chunk_size < 1:
        raise ValueError("chunk size must be positive")
    if plan_file.exists():
        plan = read_json(plan_file)
        if plan["ids_sha256"] != digest or plan["chunk_size"] != chunk_size:
            raise CachePlanMismatch(
                f"{cache_dir} was planned for a different record list or chunk size; rerun with --fresh"
            )
    else:
        write_json(
            plan_file,
            {
                "stage": stage,
                "cache_key": cache_dir.name,
                "created_at": utc_now(),
                "chunk_size": chunk_size,
                "n_records": int(len(records)),
                "ids_sha256": digest,
                "stage_code_version": STAGE_CODE_VERSIONS[stage],
                "processing_config": config.to_dict(),
            },
        )
    items = list(zip(records["ecg_id"].astype(int), records["filename_lr"].astype(str), strict=True))
    chunks = tuple(tuple(items[start : start + chunk_size]) for start in range(0, len(items), chunk_size))
    return StagePlan(stage=stage, cache_dir=cache_dir, chunks=chunks)


def _atomic_parquet(frame: pd.DataFrame, path: Path) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    frame.to_parquet(temporary, index=False)
    os.replace(temporary, path)


def process_chunk(
    raw_dir: str,
    cache_dir: str,
    chunk_name: str,
    items: tuple[tuple[int, str], ...],
    config: ProcessingConfig,
    stage: str,
) -> dict:
    """Worker entry point: process one chunk and write its tables and completion marker."""
    started = time.perf_counter()
    tables: dict[str, list[dict]] = {table: [] for table in TABLES_BY_STAGE[stage]}
    warning_counts: Counter[str] = Counter()
    record_seconds: list[float] = []
    for ecg_id, filename in items:
        record_start = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            output = extract_record(Path(raw_dir), filename, ecg_id, config, stage)
        record_seconds.append(time.perf_counter() - record_start)
        for item in caught:
            warning_counts[f"{item.category.__name__}: {str(item.message)[:160]}"] += 1
        for table, rows in output.items():
            tables[table].extend(rows)
    written = {}
    for table, rows in tables.items():
        if rows:
            _atomic_parquet(pd.DataFrame(rows), Path(cache_dir) / f"{chunk_name}.{table}.parquet")
            written[table] = len(rows)
    summary = {
        "chunk": chunk_name,
        "stage": stage,
        "n_records": len(items),
        "first_ecg_id": int(items[0][0]),
        "last_ecg_id": int(items[-1][0]),
        "tables": written,
        "n_failures": written.get("failures", 0),
        "seconds": round(time.perf_counter() - started, 3),
        "record_seconds_mean": round(sum(record_seconds) / len(record_seconds), 5),
        "record_seconds_max": round(max(record_seconds), 5),
        "warnings": dict(warning_counts.most_common(10)),
        "n_warnings": int(sum(warning_counts.values())),
        "worker_pid": os.getpid(),
        "finished_at": utc_now(),
    }
    write_json(Path(cache_dir) / f"{chunk_name}.done.json", summary)
    return summary


def run_stage(layout: RunLayout, config: ProcessingConfig, plan: StagePlan, workers: int) -> dict:
    """Process every incomplete chunk of ``plan``. Exits with code 130 (resumable) on Ctrl+C."""
    pending = [index for index in range(len(plan.chunks)) if not plan.is_done(index)]
    done_records = plan.n_records - sum(len(plan.chunks[index]) for index in pending)
    log(
        f"[extract:{plan.stage}] cache {plan.cache_dir.name}: {len(plan.chunks)} chunks, {len(pending)} pending, "
        f"{plan.n_records} records, workers={workers}"
    )
    progress = Progress(f"extract:{plan.stage}", plan.n_records, already_done=done_records)
    started_at = utc_now()
    failures_this_run = 0
    arguments = [
        (str(layout.paths.raw_dir), str(plan.cache_dir), plan.chunk_name(index), plan.chunks[index], config, plan.stage)
        for index in pending
    ]
    try:
        if workers <= 1:
            for args in arguments:
                summary = process_chunk(*args)
                failures_this_run += summary["n_failures"]
                progress.update(summary["n_records"], f"failures this run {failures_this_run}")
        elif arguments:
            with make_pool(workers) as pool:
                futures = [pool.submit(process_chunk, *args) for args in arguments]
                try:
                    for future in as_completed(futures):
                        summary = future.result()
                        failures_this_run += summary["n_failures"]
                        progress.update(summary["n_records"], f"failures this run {failures_this_run}")
                except KeyboardInterrupt:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
    except KeyboardInterrupt:
        completed = sum(plan.is_done(index) for index in range(len(plan.chunks)))
        log(
            f"\n[extract:{plan.stage}] interrupted: {completed}/{len(plan.chunks)} chunks complete and kept. "
            "Re-run the same command (or scripts/process_ptbxl.sh resume) to continue."
        )
        raise SystemExit(EXIT_INTERRUPTED) from None
    status = stage_status(plan)
    run = {
        "started_at": started_at,
        "finished_at": utc_now(),
        "wall_seconds": round(progress.elapsed, 3),
        "chunks_processed": len(arguments),
        "records_processed": int(sum(len(args[3]) for args in arguments)),
        "workers": workers,
    }
    with (plan.cache_dir / "runs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(run) + "\n")
    status.update({"this_run": run, "runs": stage_runs(plan)})
    log(
        f"[extract:{plan.stage}] complete: {status['records_done']}/{status['n_records']} records, "
        f"{status['failures']} failures, run time {format_seconds(progress.elapsed)}"
    )
    return status


def stage_status(plan: StagePlan) -> dict:
    """Completion and timing summary built from the chunk markers (also used by the ``status`` command)."""
    markers = [read_json(plan.done_marker(index)) for index in range(len(plan.chunks)) if plan.is_done(index)]
    seconds = [marker["seconds"] for marker in markers]
    warnings_total: Counter[str] = Counter()
    for marker in markers:
        warnings_total.update(marker.get("warnings", {}))
    return {
        "stage": plan.stage,
        "cache_key": plan.cache_dir.name,
        "n_chunks": len(plan.chunks),
        "chunks_done": len(markers),
        "n_records": plan.n_records,
        "records_done": int(sum(marker["n_records"] for marker in markers)),
        "complete": len(markers) == len(plan.chunks),
        "failures": int(sum(marker["n_failures"] for marker in markers)),
        "worker_seconds_total": round(sum(seconds), 2),
        "record_seconds_mean": _weighted_record_seconds(markers),
        "record_seconds_max": max((marker["record_seconds_max"] for marker in markers), default=None),
        "warnings_total": int(sum(marker.get("n_warnings", 0) for marker in markers)),
        "warning_messages": dict(warnings_total.most_common(10)),
    }


def _weighted_record_seconds(markers: list[dict]) -> float | None:
    records = sum(marker["n_records"] for marker in markers)
    if not records:
        return None
    return round(sum(marker["record_seconds_mean"] * marker["n_records"] for marker in markers) / records, 5)


def stage_runs(plan: StagePlan) -> list[dict]:
    """Every invocation that processed chunks of this plan (several when a run was interrupted and resumed)."""
    path = plan.cache_dir / "runs.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _empty(table: str) -> pd.DataFrame:
    """Typed empty table for a stage that produced no rows of this kind (for example no failures)."""
    columns = FAILURE_COLUMNS if table == "failures" else ("ecg_id",)
    frame = pd.DataFrame({column: pd.Series(dtype="object") for column in columns})
    return frame.astype({"ecg_id": "int64"})


def load_stage_tables(plan: StagePlan) -> dict[str, pd.DataFrame]:
    """Concatenate the cached chunk tables of a complete stage and verify one row per record."""
    status = stage_status(plan)
    if not status["complete"]:
        raise RuntimeError(
            f"stage {plan.stage} is incomplete ({status['chunks_done']}/{status['n_chunks']} chunks); resume it first"
        )
    frames: dict[str, list[pd.DataFrame]] = {table: [] for table in TABLES_BY_STAGE[plan.stage]}
    for index in range(len(plan.chunks)):
        marker = read_json(plan.done_marker(index))
        for table in marker["tables"]:
            frames[table].append(pd.read_parquet(plan.cache_dir / f"{plan.chunk_name(index)}.{table}.parquet"))
    tables = {table: pd.concat(parts, ignore_index=True) if parts else _empty(table) for table, parts in frames.items()}
    expected = {int(ecg_id) for chunk in plan.chunks for ecg_id, _ in chunk}
    for table, frame in tables.items():
        if frame["ecg_id"].duplicated().any():
            raise AssertionError(f"duplicate ecg_id rows in cached table {table}")
        unknown = set(frame["ecg_id"].astype(int)) - expected
        if unknown:
            raise AssertionError(f"cached table {table} contains records outside the plan: {sorted(unknown)[:5]}")
    covered = set(tables["failures"]["ecg_id"].astype(int))
    for table in TABLES_BY_STAGE[plan.stage]:
        if table != "failures":
            covered |= set(tables[table]["ecg_id"].astype(int))
    if covered != expected:
        raise AssertionError(f"{len(expected - covered)} planned records have neither output nor failure row")
    return tables
