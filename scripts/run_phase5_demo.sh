#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHONPATH=. .venv/bin/python scripts/run_phase5.py --profile fast
PYTHONPATH=. .venv/bin/pytest -q tests/ml_engine/test_phase5_explainability.py tests/test_phase4_readiness.py
