# Phase 4 testing and verification report

| Item | Value |
|---|---|
| Date | 2026-12-18/19 |
| Scope | Phase 4 comparative ML training, calibration, threshold selection, frozen held-out evaluation, artifact/inference contracts, explainability readiness, figures and report |
| Experiment | `phase4-fast-20261218` (fast demonstration profile; bounded search, not exhaustive optimisation) |

## 1. Preconditions and gates

- Phase 2–3 baseline remained intact (`09b7a4f` was the starting commit; no Phase 2–3 reprocessing performed).
- Readiness gate passed after explicit training authorisation (`config/phase4_readiness.json`, `run_training: true`, authorised 2026-12-18T18:03:13+0530). Evidence: `documentation/evidence/phase2-phase3/training_authorisation_gate.txt`.
- Fold 10 was not accessed by `train` or `freeze`. `evaluate` verified the manifest checksum and all artifact checksums before loading test data.

## 2. Commands executed

```bash
.venv/bin/python -m ruff format/check ...   # during implementation
.venv/bin/python -m pytest -q tests/ml_engine/test_phase4_models.py tests/test_phase4_readiness.py
.venv/bin/python scripts/run_phase4.py train --profile fast --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py freeze --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py evaluate --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py explainability --experiment-id phase4-fast-20261218
.venv/bin/python scripts/generate_phase4_figures.py --experiment-id phase4-fast-20261218
.venv/bin/python scripts/generate_phase4_report.py --experiment-id phase4-fast-20261218
./scripts/run_tests.sh
```

## 3. Defects found and fixed before/around evaluation

| Defect | Evidence | Fix |
|---|---|---|
| XGBoost wrapper broke sklearn `clone`/`get_params` | smoke search failed on clone | Rebuilt wrapper around installed `XGBClassifier` parameter signature while preserving `scale_pos_weight="auto_fold"` |
| Single-row all-NaN feature row rejected as non-numeric | smoke inference returned `non-numeric feature columns` | Validate dtype/numeric coercibility; NaN is allowed missingness |
| `run_phase4.py` direct execution could not import `ml_engine` | first training launch failed with `ModuleNotFoundError` | Insert repository root into `sys.path` for direct script execution |
| Loader requested unavailable parquet columns | real-data smoke load failed | Intersect requested metadata columns with available schema columns |
| Evaluation crashed after first model (`calibration_rows` dict/list mismatch) | `phase4-evaluation.log` traceback | Initialised `calibration_rows` as list |
| Paired-comparison selection used nonexistent `primary` ID pattern and wrote empty CSV | `paired_comparisons.csv` had 1 byte | Compare by manifest pathway/model family; regenerated 30 comparison rows |
| Figure latency key mismatch | figure script `KeyError: per_record_ms_median` | Use `single_record_median_ms` from benchmark output |

## 4. Actual held-out results (fold 10, frozen)

Source: `results/metrics/phase4/heldout_test_results.csv`.

| Pathway | Model | ROC-AUC | AP | Recall | Specificity | F1 | Brier | Threshold |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A | logistic_regression | 0.9246 | 0.7888 | 0.8406 | 0.8590 | 0.7052 | 0.0821 | 0.1968 |
| A | mlp | 0.9060 | 0.7846 | 0.8285 | 0.8471 | 0.6853 | 0.0830 | 0.1480 |
| A | random_forest | 0.9529 | 0.8616 | 0.8527 | 0.8947 | 0.7551 | 0.0668 | 0.2676 |
| A | xgboost | 0.9588 | 0.8742 | 0.8502 | 0.9160 | 0.7822 | 0.0632 | 0.2614 |
| B | logistic_regression | 0.8109 | 0.5451 | 0.7705 | 0.6723 | 0.5080 | 0.1262 | 0.1656 |
| B | mlp | 0.8176 | 0.5797 | 0.8213 | 0.6610 | 0.5251 | 0.1228 | 0.1685 |
| B | random_forest | 0.8260 | 0.6002 | 0.8116 | 0.6685 | 0.5254 | 0.1199 | 0.1509 |
| B | xgboost | 0.8314 | 0.6190 | 0.8019 | 0.6786 | 0.5274 | 0.1173 | 0.1495 |

Dummy baselines (both pathways): majority ROC-AUC 0.5000, stratified ROC-AUC 0.5041.

Interpretation guardrails: PTB-XL MI classification is a research proxy, not post-discharge ACS prediction. Pathway B is a single-lead feasibility study, not wearable diagnostic validation.

## 5. Target/selection outcome

- Frozen selection rule chose **A_multilead__xgboost__v1** (clinical) and **B_single_lead__random_forest__v1** (wearable) before fold 10 access.
- Recall >= 0.85 was met on held-out test by A random_forest and A xgboost; other primary models fell below 0.85.
- ROC-AUC >= 0.85 was met by all four clinical primary models; no wearable primary model met 0.85 (best 0.8314).
- The wearable held-out ROC-AUC ranking differed slightly from validation selection (xgboost slightly above RF on test), which is reported as observed; the frozen selection was not changed after seeing test data.

## 6. Artifacts and explainability

- Frozen manifest/checksum: `results/experiments/phase4-fast-20261218/experiment_manifest.json` and `.sha256`.
- Canonical metrics: `results/metrics/phase4/` (12 model rows per summary table).
- Figures: 16 PNG+SVG pairs in `results/figures/phase4/`.
- Explainability readiness (training-only backgrounds): `results/experiments/phase4-fast-20261218/explainability/`.
- Model binaries: `results/experiments/phase4-fast-20261218/artifacts/*.joblib` (gitignored).

## 7. Automated tests

Targeted Phase 4 tests:
- `tests/ml_engine/test_phase4_models.py` + `tests/test_phase4_readiness.py` passed (25 passed, 1 warning from intentionally single-class bootstrap fixture).

Full regression suite (`./scripts/run_tests.sh`): **all executed checks passed**.
- ruff check: pass
- ruff format --check: pass
- pytest: 262 passed
- pylint/pint: pass
- php artisan test: pass
- flutter analyze/test: pass
- integration: backend/dashboard/web/MQTT pass

Coverage (pytest run with `--cov=backend --cov=ml_engine --cov-branch`):
- Total: 6331 statements, 2746 missed, 1474 branches, 120 partial, **55%**.
- New Phase 4 modules covered by unit tests include evaluation/models/inference/explainability core paths; orchestration/report/visualization scripts remain largely uncovered by pytest (0% for `ml_engine/reporting/phase4_report.py` and `ml_engine/visualization/phase4.py`) because they were executed as real scripts against actual outputs.

## 8. Residual limitations

- Fast profile is a bounded demonstration search (3 iterations, 3 CV splits, 200 bootstraps); not exhaustive optimisation.
- No clinical/NHK/usability/wearable real-signal validation was performed.
- Some paired comparisons / subgroup cells may be unstable or small; interpret via CIs and sample sizes.
- Inference benchmark is model-only local latency, not end-to-end alert latency.
