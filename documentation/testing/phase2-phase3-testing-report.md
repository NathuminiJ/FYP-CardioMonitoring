# Phase 2–3 Testing and Verification Report (PTB-XL Pipeline Recovery)

| Item | Value |
|---|---|
| Date | 2026-12-18 |
| Scope | Phase 2 (dataset/labels/splits/preprocessing) + Phase 3 (feature extraction/QA/docs) recovery verification |
| Environment | macOS (Apple M2), Python 3.11.18 (`.venv`), local services on loopback |
| Raw data | PTB-XL 1.0.3 already downloaded locally (not re-downloaded) |
| Processed outputs | Existing `datasets/processed/ptbxl/v1/` outputs verified; no full reprocessing run |

## 1. Commands executed (actual)

1. `scripts/run_tests.sh` (all components) with services running.
2. Targeted critical-module coverage run (dotted module names for `--cov`; output in `documentation/evidence/phase2-phase3/targeted_coverage.txt`).
3. `scripts/process_ptbxl.sh status` (evidence already captured in `documentation/evidence/phase2-phase3/processing_status.txt`).
4. Artifact inspection via Python/pandas/parquet reads of processed outputs and metrics JSON files.
5. `scripts/check_phase4_readiness.py` (read-only Phase 4 gate; no model trained).

## 2. Results summary

| Check | Result | Evidence |
|---|---|---|
| Ruff lint | PASS | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Ruff format check | PASS | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Pytest (full `tests/`) | **244 passed** (19.26s) | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| PHPUnit (Cardio Track) | **5 passed, 19 assertions** | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Flutter analyze | PASS | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Flutter tests | **15 passed** | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Integration: backend health | PASS (healthy, DB up, MQTT up) | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Integration: Cardio Track GET / | PASS (200) | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Integration: Heart Guard web assets | PASS (200) | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |
| Integration: MQTT pub/sub | PASS (10/10 in order) | `documentation/evidence/phase2-phase3/run_tests_final_output.txt` |

## 3. Coverage (actual)

### 3.1 Full repo (from `run_tests.sh`)
- **Total branch coverage (`backend` + `ml_engine`) = 57%** (244 tests).
- This includes low-coverage CLI/report/figure/orchestration/data-download modules (`ml_engine/data/*`, `pipeline/report*.py`, `pipeline/figures/*`, `pipeline/__main__.py`, `pipeline/st_analysis.py`, `pipeline/rpeak_polarity.py`, `pipeline/delineation_validation.py`, `pipeline/assemble.py`).
- The previously reported Phase 1 figure (62%) is therefore **not comparable as an improvement** after Phase 2/3 code expansion; it is a different denominator/scope.

### 3.2 Targeted critical-module coverage (separately executed)
- **244 passed**, selected-module total **89%** (`targeted_coverage.txt`).
- Selected module coverage:
  - `backend/*` overall high (most modules 90–100%; `backend/devserver.py` 61%, `backend/__init__.py` 60%)
  - `ml_engine/config.py` 95%
  - `ml_engine/ptbxl/labels.py` 81%
  - `ml_engine/ptbxl/metadata.py` 97% (new synthetic validation tests)
  - `ml_engine/ptbxl/records.py` 89%
  - `ml_engine/ptbxl/splits.py` 100%
  - `ml_engine/preprocessing/*` 91–96%
  - `ml_engine/features/*` 88–99%
  - `ml_engine/pipeline/feature_qa.py` 84%
  - `ml_engine/pipeline/runner.py` 81%
  - `ml_engine/pipeline/parallel.py` 90%
  - `ml_engine/pipeline/io.py` 93%
  - `ml_engine/pipeline/layout.py` 84%
  - `ml_engine/pipeline/assemble.py` 54% (pure helpers covered; `run_assemble` orchestration exercised by the real pipeline run)
  - `scripts/check_phase4_readiness.py` 89%

Interpretation: critical implemented research logic (labels/splits/metadata validation/preprocessing/features/QA/runner/I/O/parallelism) is covered by meaningful tests and exceeds the 80% target where achievable. The one justified exception is the `run_assemble` orchestration body (54%): it is exercised end to end by the verified full pipeline run, not by synthetic unit fixtures; report and figure scripts remain under-covered by unit tests.

## 4. Processed PTB-XL artifact verification (no rerun)

Source: `documentation/evidence/phase2-phase3/processing_status.txt`, `results/metrics/phase2_dataset_summary.json`, `results/metrics/phase3_feature_summary.json`, `results/metrics/processing_performance.json`, parquet tables.

| Item | Actual value |
|---|---|
| Raw dataset | PTB-XL 1.0.3 (21,799 records, 18,869 patients) |
| Full processing status | Baseline complete (88/88 chunks, 21,799/21,799, failures 0); Morphology complete (88/88 chunks, 21,799/21,799, failures 0) |
| Cache keys | `baseline-d37bdddc9bae`, `morphology-657bbf4c05ec` |
| Patient overlap across partitions | 0 |
| Primary cohort rows/patients | 19,920 rows / 17,531 patients |
| Primary cohort split counts | Train 15,901 (MI 3,306 / non-MI 12,595); Validation 2,009 (MI 412 / non-MI 1,597); Test 2,010 (MI 414 / non-MI 1,596) |
| Sensitivity cohort rows/patients | 13,042 rows / 11,824 patients |
| Pathway A (multi-lead) | 397 features, 19,920 rows, 415 cols, 0 duplicate `ecg_id` |
| Pathway B (single-lead II) | 45 features, 19,920 rows, 63 cols, 0 duplicate `ecg_id` |
| Missingness (rows with any missing feature) | A 1,164/19,920; B 3,677/19,920 |
| QA status | A: 56 pass / 1 warn / 0 fail; B: 55 pass / 2 warn / 0 fail |
| Extraction wall time | Baseline 170.5s + Morphology 146.3s = 316.8s (4 workers, Apple M2) |

## 5. Defects / risks identified during recovery

1. **Documentation drift (fixed in this recovery):** research-limitations still Phase 1 (v1.0) and missing Phase 2/3 findings (including L-14/L-25/L-38/L-41 context from handover).
2. **Coverage interpretation risk:** full-repo 57% is dominated by untested CLI/report/figure/orchestration modules; not a direct regression vs Phase 1.
3. **Known scientific limitations remain (documented):** class-dependent QT missingness, 100 Hz delineation limits, lead-II proxy/domain shift, no NHK/local validation, no post-discharge outcome labels.
4. **Operational blockers unchanged:** native iOS build requires Xcode first-launch/simulator setup; wearable firmware/simulator not implemented.

## 6. Acceptance gate assessment (Phase 2–3)

| Gate item | Status | Notes |
|---|---|---|
| Dataset integrity verified | PASS | PTB-XL metadata + processed summaries present; no raw re-download |
| Label definitions / cohort manifests present | PASS | `labels/`, `splits/`, exclusion manifest present |
| Patient-level separation | PASS | 0 overlap |
| Pathway A/B ML-ready tables present | PASS | Parquet + CSV + schema JSON |
| Feature dictionaries/schemas present | PASS | `metadata/feature_dictionary.*`, schema JSONs |
| QA reports present | PASS | `reports/feature_validation_report.json` (warnings only) |
| Reproducible pipeline/scripts present | PASS | `scripts/process_ptbxl.sh`, pipeline modules, config hash/versioned outputs |
| Automated tests passing | PASS | 244 pytest + 5 PHPUnit + 15 Flutter + integrations |
| Research figures/docs present | PASS | phase2/phase3 figures + summary + architecture/research docs |

### 6.1 Phase 4 readiness gate (actual)

`scripts/check_phase4_readiness.py` was run against `config/phase4_readiness.json` after the final test pass. Every check passed: processed artifacts present; 21,799 source records; 19,920 primary rows and 17,531 patients; 4,132 MI / 15,788 non-MI; 15,901 train / 2,009 validation / 2,010 test; 0 patients in multiple partitions; 397 and 45 features; 0 QA failures; all four current-status documents present at v1.1. The config has `run_training: false`, so the gate reports **READY** without training any model. Evidence: `documentation/evidence/phase2-phase3/phase4_readiness_check.txt`.

**Conclusion:** Phase 2–3 implementation artifacts are present and verified; documentation, targeted tests and the Phase 4 readiness gate were completed in this recovery pass. Project is ready to proceed to Phase 4 planning/training setup (with documented limitations).
