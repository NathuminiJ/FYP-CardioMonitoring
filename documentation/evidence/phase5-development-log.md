# Phase 5 Development Log — Explainable AI (SHAP & LIME)

Date: 2026-12-19 (Europe/Helsinki)  
Experiment source: `phase4-fast-20261218` (frozen, no retraining)  
Phase 5 profile executed: `fast` (demonstration-safe)

## Preconditions verified
- Confirmed clean code state before Phase 5 code changes: only Phase 4 generated artifacts were untracked (`results/metrics/phase4/*`, `results/figures/phase4/*`, `results/experiments/phase4-fast-20261218/predictions/*`, `results/experiments/phase4-fast-20261218/explainability/*`).
- Confirmed latest commit: `c9d74aa Phase 4: complete fast-profile training evaluation and reporting`.
- Verified frozen selected models from `results/experiments/phase4-fast-20261218/experiment_manifest.json`:
  - Clinical: `A_multilead__xgboost__v1` (XGBoost, threshold 0.2613757721281562)
  - Wearable: `B_single_lead__random_forest__v1` (Random Forest, threshold 0.15085023184503468)
- Verified artifact SHA-256 checksums match manifest and models load via `load_frozen_model`.
- Confirmed explainability readiness artifacts exist (`background_A_multilead.parquet`, `background_B_single_lead.parquet`, readiness summaries).
- Confirmed package versions: shap 0.51.0, lime 0.2.0.1 (package present), scikit-learn 1.9.1, xgboost 3.2.0, pandas 3.1.2, numpy 2.4.6.

## Implementation
- Added Phase 5 explainability engine: `ml_engine/explainability/engine.py`.
  - Loads frozen model + manifest-selected checksum.
  - Uses existing pipeline transform steps (`schema -> impute -> scale/passthrough -> sample/passthrough`) for transformed-space explanations.
  - SHAP: `TreeExplainer` interventional, `model_output='probability'` on transformed features (uncalibrated estimator probability space); also reports deployed calibrated probability.
  - LIME: `LimeTabularExplainer` on transformed features with model probability function (`predict_proba`) and fixed seed.
  - Generates clinician/patient summaries with cautious non-diagnostic wording.
  - Loads feature metadata from `datasets/processed/ptbxl/v1/metadata/feature_dictionary.csv`.
- Added structured contract: `ml_engine/explainability/schema.py`.
- Added runner: `scripts/run_phase5.py` (`--profile fast|extended`).
- Added tests: `tests/ml_engine/test_phase5_explainability.py`.

## Execution (actual)
Command:
```bash
PYTHONPATH=. .venv/bin/python scripts/run_phase5.py --profile fast
```
Evidence log: `documentation/evidence/phase5-run.log`

Fast-profile settings (actual): background 100 (training-only), global eval 150 validation rows, LIME 6 cases/model, 500 perturbation samples, 3 LIME seed repeats, 10 SHAP latency repeats.

Outputs:
- Metrics/manifests: `results/metrics/phase5/`
- Figures: `results/figures/phase5/` (PNG+SVG)
- Experiment manifest: `results/experiments/phase5/explainability_manifest.json`

## Defects encountered / fixes
1. Initial engine imported non-existent `load_feature_specs/build_feature_table` from feature registry. Fixed by using existing feature dictionary CSV.
2. Missingness indicator metadata initially unresolved. Fixed by mapping `missingindicator_*` to raw feature names and loading feature dictionary metadata.
3. Run script had `sys.path` issue when executed as script (`ModuleNotFoundError: ml_engine`). Fixed by adding repo-root `sys.path` insertion.
4. Latency/fidelity plots failed due to key name mismatch (`role` vs `model_role`). Fixed plotting code and regenerated latency/fidelity figures.
5. Added missing `jaccard`/`rank_agreement` helpers for tests.

## Validation
- `PYTHONPATH=. .venv/bin/pytest -q tests/ml_engine/test_phase5_explainability.py tests/test_phase4_readiness.py` → 11 passed.
- Existing Phase 4 readiness tests still pass after Phase 5 additions.

## Safety / scientific constraints applied
- No retraining, no threshold changes, no fold-10 use for explanation generation.
- Validation fold 9 used only for exploratory explanations.
- Wording avoids diagnosis/causation/ACS deterioration claims.
- LIME/SHAP reported as model-behaviour explanations only.
