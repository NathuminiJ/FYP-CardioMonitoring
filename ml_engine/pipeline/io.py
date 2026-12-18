"""Small I/O helpers: atomic writes, Parquet/CSV pairs, JSON, checksums and provenance."""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import subprocess  # noqa: S404 - only used to read the local git commit identifier
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ml_engine.config import PROJECT_ROOT


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_target(path: Path) -> tuple[int, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)


def _json_default(value):
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if value is pd.NA:
        return None
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def _clean_floats(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _clean_floats(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_clean_floats(item) for item in value]
    return value


def write_json(path: Path, payload) -> Path:
    path = Path(path)
    descriptor, temporary = _atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(_clean_floats(payload), handle, indent=2, sort_keys=False, default=_json_default, allow_nan=False)
            handle.write("\n")
        os.replace(temporary, path)
    except BaseException:
        # A failed serialisation must not leave a half-written hidden file in the output directory.
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_parquet(frame: pd.DataFrame, path: Path) -> Path:
    path = Path(path)
    descriptor, temporary = _atomic_target(path)
    os.close(descriptor)
    frame.to_parquet(temporary, index=False, engine="pyarrow", compression="zstd")
    os.replace(temporary, path)
    return path


def write_csv(frame: pd.DataFrame, path: Path, float_format: str | None = None) -> Path:
    path = Path(path)
    descriptor, temporary = _atomic_target(path)
    os.close(descriptor)
    frame.to_csv(temporary, index=False, float_format=float_format)
    os.replace(temporary, path)
    return path


def write_table(frame: pd.DataFrame, path_without_suffix: Path, csv: bool = True) -> list[Path]:
    """Write ``<name>.parquet`` (canonical) and, optionally, ``<name>.csv`` for human inspection."""
    base = Path(path_without_suffix)
    written = [write_parquet(frame, base.with_suffix(".parquet"))]
    if csv:
        written.append(write_csv(frame, base.with_suffix(".csv"), float_format="%.6g"))
    return written


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def git_commit() -> str | None:
    """Current commit hash of the project repository, or ``None`` outside a git checkout."""
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            ["git", "rev-parse", "HEAD"],  # noqa: S607 - git is resolved from PATH deliberately
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def git_dirty() -> bool | None:
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "status", "--porcelain", "--untracked-files=no"],  # noqa: S607
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return bool(result.stdout.strip())


def environment_info() -> dict:
    import neurokit2
    import pyarrow
    import scipy
    import wfdb

    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scipy": scipy.__version__,
        "wfdb": wfdb.__version__,
        "neurokit2": neurokit2.__version__,
        "pyarrow": pyarrow.__version__,
    }


def relative_to_project(path: Path) -> str:
    """Repository-relative path for reports (avoids writing absolute, user-specific paths)."""
    path = Path(path).resolve()
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return path.name
