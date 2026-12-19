# Explainability Engine (Phase 5)

## Purpose
Provides SHAP and LIME explanations for the **frozen** Phase 4 selected PTB-XL MI-proxy models. The engine explains model behaviour only.

## Frozen models (no retraining)
- Clinical: `A_multilead__xgboost__v1` (`A_multilead`, 397 raw features, threshold 0.2613757721281562)
- Wearable-feasibility: `B_single_lead__random_forest__v1` (`B_single_lead`, 45 raw features, threshold 0.15085023184503468)

Artifacts are loaded by manifest path + SHA-256 checksum (`ml_engine.models.artifact.load_frozen_model`).

## Pipeline/feature integrity
- Raw inputs validated against frozen feature order (`validate_feature_frame`).
- Explanations use the fitted preprocessing pipeline steps (schema/imputation/missing indicators; scaling passthrough as trained). No duplicate preprocessing.
- Transformed feature names come from `transformed_feature_names`.
- Feature metadata/human descriptions come from `datasets/processed/ptbxl/v1/metadata/feature_dictionary.csv`.
- Missingness indicators (`missingindicator_*`) are mapped back to raw features and labelled as missingness indicators.

## SHAP
- Explainer: `shap.TreeExplainer` for both selected tree models.
- Configuration: `feature_perturbation="interventional"`, `model_output="probability"`.
- Background: training-only background parquet from Phase 4 readiness (`results/experiments/phase4-fast-20261218/explainability/background_*.parquet`), sampled deterministically.
- Output space: **uncalibrated** estimator positive-class probability. Additivity is checked in this space (`base + sum(SHAP) ~= model probability`).
- Deployed score: calibrated probability (`FrozenModel.predict_probability`) is also reported; threshold is applied to calibrated score for predicted class.

## LIME
- Explainer: `lime.lime_tabular.LimeTabularExplainer` on transformed features.
- `predict_fn` returns class probabilities from estimator on transformed inputs.
- Settings recorded per run: num_features, num_samples, random seed, discretize_continuous.
- Fidelity: absolute error between local surrogate prediction and uncalibrated model probability.

## Outputs / contract
Structured payload fields (see `ml_engine/explainability/schema.py`): explanation/prediction/model IDs, pathway, method, scores, threshold, predicted class, status, base value, output space, top features, durations, timestamps, clinician/patient summaries, limitations, error.

## Safety boundaries
- PTB-XL MI classification is a research proxy, not post-discharge ACS deterioration prediction.
- Attributions are model-behaviour explanations, not physiological causation or diagnosis.
- No clinician validation / NHK / AD8232 clinical validation claims.
- Validation fold used for exploratory explanations; test fold not used.
