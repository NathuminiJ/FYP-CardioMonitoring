"""Bounded process parallelism and progress reporting shared by the pipeline stages."""

from __future__ import annotations

import multiprocessing
import os
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any

# Each worker processes one record at a time; numerical libraries must not start their own thread pools on top of
# the process pool, otherwise 4 workers x 8 BLAS threads would oversubscribe the 8-core development machine.
THREAD_LIMIT_VARIABLES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
MAX_WORKERS = 4


def default_workers() -> int:
    """At most four workers, leaving at least two cores free for the services and the editor."""
    return max(1, min(MAX_WORKERS, (os.cpu_count() or 2) - 2))


def bounded_workers(requested: int | None) -> int:
    if requested is None:
        return default_workers()
    if requested < 1:
        raise ValueError("--workers must be at least 1")
    return min(requested, max(1, (os.cpu_count() or 2)))


def make_pool(workers: int) -> ProcessPoolExecutor:
    """A ``spawn`` process pool whose workers run single-threaded numerical code."""
    for variable in THREAD_LIMIT_VARIABLES:
        os.environ.setdefault(variable, "1")
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))


def format_seconds(seconds: float) -> str:
    seconds = max(0, round(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}h{minutes:02d}m{secs:02d}s" if hours else f"{minutes}m{secs:02d}s"


class Progress:
    """Prints completed/total, rate and an estimate of the remaining time after each completed unit of work."""

    def __init__(self, label: str, total_items: int, already_done: int = 0) -> None:
        self.label = label
        self.total = total_items
        self.done = already_done
        self.initial = already_done
        self.started = time.perf_counter()

    def update(self, items: int, extra: str = "") -> None:
        self.done += items
        elapsed = time.perf_counter() - self.started
        processed = self.done - self.initial
        rate = processed / elapsed if elapsed > 0 else 0.0
        remaining = (self.total - self.done) / rate if rate > 0 else float("nan")
        percent = 100.0 * self.done / self.total if self.total else 100.0
        eta = format_seconds(remaining) if remaining == remaining else "?"
        message = (
            f"[{self.label}] {self.done}/{self.total} ({percent:5.1f}%) | {rate:6.1f} rec/s | "
            f"elapsed {format_seconds(elapsed)} | ETA {eta}"
        )
        print(f"{message} | {extra}" if extra else message, flush=True)

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self.started


def log(message: str) -> None:
    print(message, file=sys.stdout, flush=True)


def map_tasks(
    function: Callable[[Any], Any], tasks: Sequence[Any], workers: int, label: str, report_every: int = 250
) -> list[Any]:
    """Apply a picklable module-level ``function`` to every task with bounded parallelism (unordered results)."""
    progress = Progress(label, len(tasks))
    results: list[Any] = []
    pending = 0

    def collect(result: Any) -> None:
        nonlocal pending
        results.append(result)
        pending += 1
        if pending >= report_every or len(results) == len(tasks):
            progress.update(pending)
            pending = 0

    if workers <= 1:
        for task in tasks:
            collect(function(task))
        return results
    with make_pool(workers) as pool:
        futures = [pool.submit(function, task) for task in tasks]
        for future in as_completed(futures):
            collect(future.result())
    return results
