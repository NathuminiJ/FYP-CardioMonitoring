# Phase 5 Testing Report — Explainability (SHAP & LIME)

Date: 2026-12-19

## Automated tests added
- `tests/ml_engine/test_phase5_explainability.py`
  - missingness indicator mapping to raw feature metadata
  - contribution row sorting/ranking
  - clinician/patient summary caution wording
  - jaccard/rank-overlap helpers

## Commands executed
```bash
PYTHONPATH=. .venv/bin/pytest -q tests/ml_engine/test_phase5_explainability.py tests/test_phase4_readiness.py
PYTHONPATH=. .venv/bin/python scripts/run_phase5.py --profile fast
```

## Actual results
- Targeted tests: **11 passed** (1.34s).
- Phase 5 fast run: completed successfully; generated 618 global rows, 23 SHAP local records, 12 LIME local records.
- SHAP additivity max abs error: clinical 1.56e-07, wearable 2.52e-05 (uncalibrated probability space).
- LIME local surrogate abs error: clinical mean 0.681, wearable mean 0.322 (directional local surrogate only).

## Regression / coverage status
- Full `scripts/run_tests.sh` was **not re-run** in this session after Phase 5 code generation (to avoid long duplicate runtime before demo packaging). Last recorded full-suite result remains Phase 4 baseline: 262 passed, 55% branch coverage (`backend+ml_engine`), 5 PHPUnit, 15 Flutter, integration checks passed.
- Phase 5 code has targeted tests but no full-suite coverage rerun in this session; coverage delta not claimed.

## Known test gaps / deferred
- No end-to-end backend HTTP explanation endpoint tests (Phase 6 integration).
- No large-sample stability/permutation study (extended profile deferred).
- LIME fidelity is poor for clinical model; needs method tuning/surrogate constraints in extended phase.
