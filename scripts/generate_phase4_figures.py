#!/usr/bin/env python3
"""Generate all Phase 4 research figures from frozen experiment outputs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from ml_engine.visualization.phase4 import generate_all  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-id", default="phase4-fast-20261218")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    written = generate_all(args.experiment_id, args.output_dir)
    print(f"Generated {len(written)} figure files for {args.experiment_id}")
    for path in written:
        print(f"  {path.relative_to(_REPOSITORY_ROOT) if path.is_relative_to(_REPOSITORY_ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
