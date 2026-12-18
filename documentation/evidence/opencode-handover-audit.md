# OpenCode handover audit (Phase 2–3 recovery)

| Item | Value |
|---|---|
| Date | 2026-12-18 (local) |
| Auditor | OpenCode (GPT-5.4-based coding agent session) |
| Branch / HEAD | `main` @ `a11102c` ("docs: record Git verification, final checks and UI network evidence") |
| Working tree at audit start | Dirty: modified Phase 1 docs/config files and many untracked Phase 2–3 implementation/docs/results/test files (no destructive actions taken) |

## 1. Recovery actions taken (safety)

- Inspected `git status`, `git log`, key docs, code, tests, processed outputs, metrics, and evidence files.
- Checked for running processing jobs (`ps`): no active `process_ptbxl`/pytest training jobs; only VS Code Pylance/Python helpers and local dev servers (backend + static Heart Guard web) were running.
- **Did not** run `git reset --hard`, `git clean`, or destructive checkout.
- **Did not** re-download PTB-XL raw data.
- **Did not** rerun full 21,799-record extraction (valid processed outputs already present).

## 2. Repository state (actual)

### Implemented / present (verified by inspection)
- **Phase 1 foundation** committed in `bbb9eef` + docs/evidence commit `a11102c`.
- **PTB-XL raw data** present locally under `datasets/raw/ptb-xl/1.0.3/` (gitignored). Phase 1 verification evidence reports 43,605/43,605 checksum-verified files.
- **Phase 2/3 code present (uncommitted):** `ml_engine/config.py`, `ml_engine/ptbxl/*`, `ml_engine/preprocessing/*`, `ml_engine/features/*`, `ml_engine/pipeline/*`, `ml_engine/multimodal/*`, `scripts/process_ptbxl.sh`.
- **Phase 2/3 tests present (uncommitted):** `tests/ml_engine/test_labels_and_splits.py`, `test_preprocessing.py`, `test_features.py`, `test_feature_qa.py`, `test_pipeline_runner.py`, `test_multimodal.py`, `test_ptbxl_real_data.py`, `test_reports_figures.py`, plus `conftest.py`.
- **Processed PTB-XL v1 outputs present (gitignored):** `datasets/processed/ptbxl/v1/` contains labels, splits, quality, features, ML-ready tables, metadata, reports, exclusions, cache.
- **Research metrics/figures present:** `results/metrics/*.json` (phase2/phase3 summaries, performance, ST-filter analysis, r-peak polarity, delineation validation, signal quality) and `results/figures/phase2|phase3/*.png|svg` plus `results/tables/*`, `results/phase2_phase3_research_summary.md`.
- **Phase 2/3 docs present (uncommitted):** dataset selection/justification, ECG preprocessing, feature engineering, TDRs updated (v1.1 draft in file), data-flow/API contract updates, evidence logs.

### Partially/administratively incomplete at audit start
- `documentation/requirements/research-limitations.md` was still **v1.0 (Phase 1 only)** and did not record Phase 2/3 limitations/findings (including L-14/L-25/L-38/L-41 context requested by handover).
- No `documentation/testing/phase2-phase3-testing-report.md` existed (only phase1 report existed).
- No `documentation/evidence/opencode-handover-audit.md` existed.
- `PROJECT_STATUS.md` / `CHANGELOG.md` still described Phase 1 as latest completed phase and did not record Phase 2/3 completion status.
- Phase 2/3 evidence folder contained command outputs (`processing_status.txt`, `pytest_results.txt`, `run_tests_output.txt`, `verify_environment.txt`) but no phase-specific narrative testing report.

## 3. Processed dataset / pipeline verification (no rerun)

Source: `datasets/processed/ptbxl/v1/*`, `results/metrics/phase2_dataset_summary.json`, `results/metrics/phase3_feature_summary.json`, `results/metrics/processing_performance.json`.

- Processing status: baseline and morphology **complete** (88/88 chunks each, 21,799/21,799 records, 0 failures). Cache keys: `baseline-d37bdddc9bae`, `morphology-657bbf4c05ec`.
- Dataset: PTB-XL 1.0.3, 21,799 records, 18,869 patients, 10 official stratified folds.
- Patient overlap across partitions (manifest): **0** patients in multiple partitions.
- Primary cohort (`primary_mi_vs_rest`, age>=18, MI likelihood>=50): **19,920 rows / 17,531 patients** (MI 4,132; non-MI 15,788).
  - Train (folds 1–8): 15,901 (MI 3,306 / non-MI 12,595)
  - Validation (fold 9): 2,009 (MI 412 / non-MI 1,597)
  - Test (fold 10): 2,010 (MI 414 / non-MI 1,596)
- Sensitivity cohort (`sensitivity_mi_vs_norm`): 13,042 rows / 11,824 patients (MI 4,132 / pure-normal 8,910).
- Feature tables:
  - Pathway A (12-lead): **397 features**, 19,920 rows, 415 columns total, 0 duplicate `ecg_id`.
  - Pathway B (single-lead II, wearable-compatible): **45 features**, 19,920 rows, 63 columns total, 0 duplicate `ecg_id`.
- Missingness (feature rows with any missing feature): A 1,164/19,920; B 3,677/19,920 (expected; QT missingness class-dependent and documented).
- QA: A 56 pass / 1 warn / 0 fail; B 55 pass / 2 warn / 0 fail (warnings are QTc plausibility outliers only).
- Extraction performance (Apple M2, 4 workers): baseline 170.5s (127.9 rec/s), morphology 146.3s (149.0 rec/s), total 316.8s for 21,799 records.

## 4. Tests / coverage (actual)

Executed during recovery audit:
- `scripts/run_tests.sh` (all components, services running): **PASS**. Python lint/format passed; **244 pytest passed**; dashboard Pint + 5 PHPUnit passed; Flutter analyze + 15 tests passed; integration checks passed (backend health, dashboard, Heart Guard web assets, MQTT 10/10 in order). Evidence: `documentation/evidence/phase2-phase3/run_tests_final_output.txt`.
- Targeted critical-module coverage run (pytest-cov): **244 passed**, selected-module total **89%**. Selected critical modules coverage: `backend` mostly 90–100%, `ml_engine/config.py` 95%, `ml_engine/ptbxl/labels.py` 81%, `ptbxl/metadata.py` 97%, `ptbxl/records.py` 89%, `ptbxl/splits.py` 100%, preprocessing 91–96%, features 88–99%, `pipeline/feature_qa.py` 84%, `pipeline/runner.py` 81%, `pipeline/parallel.py` 90%, `pipeline/io.py` 93%, `pipeline/layout.py` 84%, `pipeline/assemble.py` 54% (`run_assemble` orchestration exercised by the verified real pipeline run), `scripts/check_phase4_readiness.py` 89%.

Notes:
- Full-repo `backend+ml_engine` coverage from `run_tests.sh` is 57% because it includes CLI/report/figure/pipeline orchestration modules and acquisition scripts not fully unit-covered; this is reported honestly. The read-only Phase 4 gate also passes with `run_training=false`; no model was trained.
- No tests were fabricated; no destructive cleanup was performed.

## 5. Gaps / risks remaining

- `pipeline/report*.py`, `pipeline/figures/*`, `pipeline/st_analysis.py`, `pipeline/rpeak_polarity.py`, `pipeline/delineation_validation.py`, and `ml_engine/data/*` still have low unit-test coverage (many are exercised by real runs/artifacts). `assemble.py` pure helpers now have targeted tests; only its orchestration body remains at 54%.
- Research limitations are now v1.1 and capture Phase 2/3 realities (patient multiplicity/statistical dependence, label noise, domain shift, 100 Hz delineation limits, class-dependent missingness/quality flags, no wearable validation, no NHK data, no clinical outcome labels).
- Phase 4 model training has not started by design. The readiness gate passes with `run_training=false`; no model-performance claims exist.
- Firmware/simulator remain unimplemented (planned). iOS native build remains blocked by Xcode first-launch/simulator runtime (Phase 1 blocker).

## 6. Recommended next actions (priority)

1. **Done during recovery:** limitations v1.1, Phase 2/3 testing report, PROJECT_STATUS/CHANGELOG/RTM updates, targeted pipeline/metadata tests and the Phase 4 readiness gate. The remaining step is the local commit after this final acceptance check.
2. Start Phase 4 only after an explicit recorded change to `run_training=true`: train LR/RF/XGBoost/MLP on Pathways A and B with grouped CV by `cv_fold`, train-only imputation/scaling/imbalance handling, fixed seeds, fold-9 threshold/model selection and fold-10 held out until the frozen final evaluation.
3. Remaining test work is limited to report/figure/orchestration helpers; do not pad coverage or claim fake results.
4. Keep wearable/NHK claims constrained; implement simulator/firmware only after the core ML demo slice is stable.
