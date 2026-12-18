# Reproducibility Plan and Controls

| Item | Value |
|---|---|
| Document status | v1.0, end of Phase 1 (18 December 2026) |
| Goal | Anyone with this repository, the public PTB-XL 1.0.3 data and a comparable Mac can rebuild the environment, re-acquire and verify the data, re-run the tests and (from Phase 2) regenerate every reported result. |
| Related | [TDR-002](technical-decision-records.md#tdr-002-python-311-virtual-environment-with-a-pinned-lock-file), [TDR-011](technical-decision-records.md#tdr-011-ptb-xl-103-at-100-hz-with-the-recommended-folds), [data flow R1–R2](data-flow.md), [research limitations](../requirements/research-limitations.md) |

## 1. What is controlled

| Layer | Control | Status | Where |
|---|---|---|---|
| Source code | Git history, local repository (no remote yet) | IMPLEMENTED | `.git/` |
| Python environment | Python 3.11.18 `.venv`. Direct dependencies in `requirements.txt`, exact versions of all 165 packages in `requirements-lock.txt`. The header records the generator command, date, OS, architecture and Python version. | IMPLEMENTED | `requirements*.txt` |
| PHP / JavaScript | `composer.lock` and `package-lock.json` committed. `npm ci` installs exactly the locked tree. | IMPLEMENTED | `cardio-track/` |
| Dart / Flutter | `pubspec.lock` committed. Flutter 3.50.1 / Dart 3.14.0 recorded. | IMPLEMENTED | `heart_guard/` |
| System tools | Versions captured by `scripts/verify_environment.sh` | IMPLEMENTED | [environment_report.md](../evidence/phase1/environment_report.md) |
| Dataset identity | PTB-XL **1.0.3** only, DOI 10.13026/kfzx-aw45. The download source and the mirror it redirected to are both recorded. | IMPLEMENTED | `datasets/metadata/ptbxl_provenance.json` |
| Dataset integrity | Every file is checked against the official `SHA256SUMS.txt`. The digest of that checksum file is stored per run, so a silent upstream change would be detected. | IMPLEMENTED | `ptbxl_verification_report.json` |
| Acquisition history | Append-only provenance runs (3 so far) with tool version, Python, platform, start and finish times, files selected, downloaded, already verified and failed, and bytes | IMPLEMENTED | `ptbxl_provenance.json` |
| Data split | Authors' `strat_fold`: folds 1–8 train, 9 validation, 10 test. 0 patients span folds (verified). | IMPLEMENTED (verified); used from Phase 2 | verification report |
| Randomness | `GLOBAL_RANDOM_SEED = 42` (`.env.example`). Already used by the environment smoke test (`scripts/verify_python_env.py`, `SEED = 42`). | PARTLY IMPLEMENTED | see §3 |
| Experiment records | One manifest per experiment run (§4) | PLANNED (Phase 2) | `results/experiments/` |
| Results | Metrics and figures are generated only by code from manifests. No hand-edited or placeholder numbers. `results/` is currently empty because no experiments have been run. | Policy IMPLEMENTED | `results/` |

## 2. Rebuilding from a clean checkout

```bash
# 1. Toolchain check (read-only; prints what is missing)
scripts/verify_environment.sh

# 2. Install project dependencies (idempotent; no sudo)
scripts/install_dependencies.sh      # .venv from requirements-lock.txt, composer/npm, flutter pub get

# 3. Acquire and verify PTB-XL 1.0.3 (resumable; metadata first, then 100 Hz records)
scripts/download_ptbxl.sh --scope metadata
scripts/download_ptbxl.sh --scope records100
scripts/verify_ptbxl.sh              # full SHA-256 verification

# 4. Run every test suite and the live integration probes
scripts/start_all.sh
scripts/run_tests.sh
```

The commands above were run in Phase 1. Their outcomes, such as an idempotent rerun of `install_dependencies.sh` with no changes and a metadata rerun with 7 files already present and verified, are listed in the [Phase 1 testing report](../testing/phase1-testing-report.md).

## 3. Sources of non-determinism and how they will be handled

| Source | Handling (Phase 2 onwards) |
|---|---|
| Model initialisation and bootstrapping (RF, MLP, LR solvers) | `random_state = GLOBAL_RANDOM_SEED` passed explicitly to every estimator, splitter and resampler |
| Oversampling (SMOTE and variants) | Inside an `imblearn.pipeline.Pipeline` with a fixed `random_state`, fitted on training folds only |
| XGBoost | `random_state` fixed, `tree_method = "hist"` on CPU. The thread count is recorded in the manifest. |
| SHAP (sampling-based explainers) and LIME | Fixed seeds (`random_state` for LIME, a seeded background sample for SHAP). The background set's record IDs are stored in the manifest. |
| Cross-validation folds | Defined by the dataset (`strat_fold`), not by random splitting |
| Floating point and BLAS | Results can differ in the last digits between machines and BLAS builds. The manifest records the platform and library versions, and results are compared with tolerances, not exact equality. |
| Timing measurements (inference and explanation latency) | Not deterministic by nature. Reported as median and IQR over repeated runs, with the hardware recorded and warm-up runs excluded. |

## 4. Planned experiment manifest (Phase 2)

Every experiment run will write `results/experiments/<experiment_id>/manifest.json`, containing:

* `experiment_id`, start and end time (UTC), and the git commit hash with a dirty-tree flag
* SHA-256 of `requirements-lock.txt`, and the Python, OS and architecture
* the dataset name, version, `sha256sums_digest`, scope and the record IDs per split
* `GLOBAL_RANDOM_SEED` and every other seed used
* the complete configuration (preprocessing, features, model hyperparameter search space, CV scheme, threshold-selection rule)
* output paths for metrics (`results/metrics/`), figures (`results/figures/`) and models (git-ignored binaries with their SHA-256 recorded)

Rules:

1. A result appears in the dissertation only if a manifest exists for it.
2. The test fold (fold 10) is evaluated **once per final model family**, after model selection on folds 1–9. Its use is logged in the manifest.
3. Failed or negative experiments are kept and reported, not deleted.

## 5. Known reproducibility limits

* The lock file was generated on macOS arm64. Some wheels (for example `xgboost`, `numpy`) are platform-specific, so another OS or architecture may resolve different builds. The direct dependency ranges in `requirements.txt` remain usable there.
* XGBoost on macOS needs Homebrew `libomp` (TDR-002). `scripts/verify_environment.sh` reports it.
* PTB-XL is downloaded from PhysioNet, not stored in Git. If PhysioNet ever changed a version-1.0.3 file, the checksum verification would fail loudly instead of silently using different data.
* The iOS build cannot be reproduced on this machine until the Xcode first-launch and iOS platform installation are completed (USER ACTION, see `PROJECT_STATUS.md`).
