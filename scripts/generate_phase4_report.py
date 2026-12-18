#!/usr/bin/env python3
"""Generate the Markdown Phase 4 results report from frozen outputs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from ml_engine.reporting.phase4_report import render  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-id", default="phase4-fast-20261218")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    output = render(args.experiment_id, args.output)
    print(f"Wrote {output.relative_to(_REPOSITORY_ROOT) if output.is_relative_to(_REPOSITORY_ROOT) else output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
