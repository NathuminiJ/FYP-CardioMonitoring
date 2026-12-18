# Machine-learning pipeline (Phase 4)

## Research scope

The ML pipeline evaluates binary MI versus non-MI classification on PTB-XL as a **retrospective research proxy**. It does not predict post-discharge acute coronary syndrome deterioration, readmission or mortality, and it is not clinical validation. Pathway B is a single-lead technical feasibility study; its performance must not be represented as wearable diagnostic accuracy.

## Inputs and partitions

Frozen Phase 2–3 ML-ready tables are read from `datasets/processed/ptbxl/v1/ml_ready/`. Two feature schemas are used:

- Pathway A: 397 clinical multi-lead features;
- Pathway B: 45 single-lead features.

Official PTB-XL folds 1–8 are training/validation folds, fold 9 is reserved for threshold selection and model choice, and fold 10 is sealed until the manifest is frozen. The loader defaults to train and validation only. It verifies that no patient appears in two partitions and keeps `ecg_id`, `patient_id`, folds, labels, diagnosis fields, demographics and signal-quality classes out of the feature matrix; they remain available for grouping and descriptive analysis only.

## Leakage controls

1. One fitted imputer with missingness indicators per model and search candidate; no global preprocessing.
2. Scalers, samplers and imbalance weights are inside the pipeline and are fitted only on the current training fold.
3. Grouped cross-validation uses patient IDs; MLP internal random early stopping is disabled.
4. SMOTE is restricted to the linear reference model; tree and MLP searches use passthrough and random oversampling only.
5. Platt calibration is fitted on training-fold out-of-fold predictions, never on validation or test labels.
6. Validation fold 9 alone sets thresholds and ranks models. Fold 10 is inaccessible until the manifest checksum is frozen.
7. The frozen artifact contains the fitted preprocessing and model, feature schema, calibration, threshold and version metadata. A SHA-256 checksum is verified before every load.

## Reproducible commands

Run from the repository root with the existing `.venv`:

```bash
.venv/bin/python scripts/check_phase4_readiness.py
.venv/bin/python scripts/run_phase4.py train --profile fast --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py freeze --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py evaluate --experiment-id phase4-fast-20261218
.venv/bin/python scripts/run_phase4.py explainability --experiment-id phase4-fast-20261218
.venv/bin/python scripts/generate_phase4_figures.py --experiment-id phase4-fast-20261218
.venv/bin/python scripts/generate_phase4_report.py --experiment-id phase4-fast-20261218
```

`all` performs the first four stages in order. Training caches each pathway/model configuration, so an interrupted run resumes rather than reprocessing signals. The extended profile is a larger bounded search (`config/phase4_extended.json`); neither profile claims exhaustive optimisation. No command downloads data or reruns Phase 2–3 feature extraction.

The freeze step writes `results/metrics/phase4/experiment_manifest.json`, its checksum, the model registry and frozen aliases before evaluation. `evaluate` verifies the manifest, artifact checksums and the absence of unauthorised test access, then writes held-out metrics and prediction tables. Canonical results for the active experiment are copied to `results/metrics/phase4/`; full artifacts remain in `results/experiments/<experiment_id>/`.

## Models and evaluation

LR, RF, XGBoost and MLP use deterministic bounded randomised searches with grouped CV on folds 1–8. Dummy majority and stratified baselines are trained for context. Metrics include accuracy, precision, recall/sensitivity, specificity, F1, ROC-AUC, average precision and trapezoidal PR-AUC, Brier score and confusion counts. Select thresholds meet recall ≥ 0.85, specificity ≥ 0.10 and predicted-positive rate ≤ 0.90, then maximise ROC-AUC, specificity, average precision, F1, speed and interpretability in that order. Failures are reported; thresholds are not silently tuned on test data.

Uncertainty uses 95% patient-clustered bootstrap intervals and paired patient-clustered comparisons. Subgroups are descriptive only. Calibration uses training-fold OOF Platt scaling with reliability diagrams. Model-only inference timing is measured from frozen artifacts; it is not end-to-end three-second alert latency.

## Inference and explainability

`ml_engine/inference/phase4.py` exposes `Phase4InferenceService`, which validates the exact feature schema, rejects forbidden columns, applies the frozen pipeline, uses the calibrated positive-class probability and frozen threshold, and returns structured errors and timing. `ml_engine/explainability/readiness.py` prepares a training-only SHAP background and LIME prediction function for Phase 5; no SHAP/LIME result is reported as a clinical claim here.

## Generated artifacts

- `results/metrics/phase4/*.csv` and `*.json`: canonical metrics, registries, calibration and benchmark outputs.
- `results/figures/phase4/*.png` and `*.svg`: figures generated from frozen outputs only.
- `documentation/evidence/phase4-research-results.md`: report generated from the same outputs.
- `results/experiments/<experiment_id>/artifacts/*.joblib`: frozen models, intentionally excluded from Git.

All figures and report statements are reproducible from the experiment ID and checksums; no performance value is hand-entered.
