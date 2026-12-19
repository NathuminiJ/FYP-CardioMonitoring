# Phase 5 Research Results — Explainability (SHAP & LIME)

Experiment: `phase4-fast-20261218` (frozen)  
Phase 5 run profile: `fast` (2026-12-19)  
Data partition used for explanations: validation fold 9 only (exploratory; no model/threshold selection)

## 1. Model artifact verification
| Role | Model | Pathway | Threshold | Artifact checksum (manifest) | Load/check |
|---|---|---|---:|---|---|
| Clinical selected | `A_multilead__xgboost__v1` | A_multilead (397 raw features) | 0.2613757721281562 | `3d05b1c3...7215b` | verified |
| Wearable-feasibility selected | `B_single_lead__random_forest__v1` | B_single_lead (45 raw features) | 0.15085023184503468 | `cb2206b0...43757` | verified |

Manifest checksum also verified (`experiment_manifest.sha256`). No retraining performed.

## 2. SHAP implementation (actual)
- Method: TreeSHAP (`shap.TreeExplainer`) with `feature_perturbation='interventional'`, `model_output='probability'`.
- Background: training-only Phase 4 background parquet (100 rows used in fast profile).
- Input space: transformed model input (after schema/imputation/indicators; scaling/passthrough as in frozen pipeline).
- Output space: uncalibrated positive-class probability (explainer space). Deployed calibrated score also reported.
- Additivity check (SHAP): reconstructed = base_value + sum(SHAP). Observed max abs error: clinical 1.56e-07, wearable 2.52e-05 (validation cases).

## 3. LIME implementation (actual)
- Method: `LimeTabularExplainer` (tabular, classification, discretize_continuous=True).
- Background: same training-only transformed background (100 rows).
- Perturbation samples: 500 (fast profile), num_features=10, seed=42.
- Local fidelity (abs error |surrogate - uncalibrated model prob|): clinical mean 0.681 (max 0.806, n=6), wearable mean 0.322 (max 0.563, n=6). This indicates LIME surrogate is useful for local directional inspection but not a faithful global/probability reconstruction.

## 4. Global SHAP importance (top 10)
### Clinical (A_multilead XGBoost)
Source: `results/metrics/phase5/shap_global_importance_clinical.csv`
1. `V3__r_amp_mv` (V3, mV, mean|SHAP|=0.05315)
2. `V2__q_dur_ms` (V2, ms, 0.04727)
3. `AVR__t_amp_mv` (AVR, mV, 0.04057)
4. `V3__q_amp_mv` (V3, mV, 0.02369)
5. `V2__st_j0_mv` (V2, mV, 0.02367)
6. `V6__st_j60_mv` (V6, mV, 0.02047)
7. `V6__q_amp_mv` (V6, mV, 0.01830)
8. `V2__r_amp_mv` (V2, mV, 0.01515)
9. `AVR__q_amp_mv` (AVR, mV, 0.01292)
10. `V4__t_amp_mv` (V4, mV, 0.01273)

### Wearable-feasibility (B_single_lead Random Forest, lead-II proxy)
Source: `results/metrics/phase5/shap_global_importance_wearable.csv`
1. `sl__q_dur_ms` (II, ms, 0.07663)
2. `sl__st_j0_mv` (II, mV, 0.04674)
3. `sl__q_amp_mv` (II, mV, 0.04606)
4. `sl__r_amp_mv` (II, mV, 0.04331)
5. `sl__t_amp_mv` (II, mV, 0.04127)
6. `sl__st_j60_mv` (II, mV, 0.03980)
7. `sl__median_mv` (II, mV, 0.03257)
8. `sl__mean_mv` (II, mV, 0.02696)
9. `sl__mad_mv` (II, mV, 0.02357)
10. `sl__p05_mv` (II, mV, 0.01870)

## 5. Representative local explanations (actual)
Source: `results/metrics/phase5/shap_local_explanations.json`

| Model | Case | Row | True | Cal. score | Pred | Top SHAP contributors (direction) |
|---|---|---:|---:|---:|---:|---|
| Clinical XGB | true_positive | 154 | 1 | 0.9972 | 1 | V3__r_amp_mv +, V2__r_amp_mv +, V2__q_dur_ms + |
| Clinical XGB | false_positive | 534 | 0 | 0.9851 | 1 | V3__r_amp_mv +, V2__q_dur_ms +, V3__q_amp_mv + |
| Clinical XGB | false_negative | 1873 | 1 | 0.0134 | 0 | V2__q_dur_ms -, AVF__q_dur_ms -, V2__r_amp_mv - |
| Wearable RF | true_positive | 1230 | 1 | 0.9824 | 1 | sl__q_dur_ms +, sl__median_mv +, sl__q_amp_mv + |
| Wearable RF | false_positive | 1414 | 0 | 0.9054 | 1 | sl__q_dur_ms +, sl__q_amp_mv +, sl__median_mv + |

These cases were selected by deterministic bucket rules (TP/TN/FP/FN/near-threshold/high-confidence/missingness) on validation data.

## 6. Agreement (SHAP vs LIME)
Source: `results/metrics/phase5/explanation_agreement.csv`
- Clinical: mean Jaccard top-5 0.019, top-10 0.009; direction agreement on overlap 1.0 but overlap count was small.
- Wearable: mean Jaccard top-5 0.433, top-10 0.354; direction agreement 0.40 (top-5) / 0.367 (top-10).
Interpretation: limited overlap is expected because SHAP (TreeSHAP, transformed feature space, probability contribution) and LIME (local linear surrogate on discretized perturbations) use different explanation mechanisms; agreement does not prove clinical correctness.

## 7. Stability
Source: `results/metrics/phase5/explanation_stability.csv`
- SHAP repeated identical input: max abs difference 0.0 (clinical and wearable; deterministic TreeSHAP path).
- LIME top-5 Jaccard across 3 seeds (same case): clinical 0.204, wearable 1.000 (fast-profile small sample; not a general stability claim).

## 8. Latency (explanation only, not end-to-end alert latency)
Source: `results/metrics/phase5/explanation_benchmark.json`
- Clinical XGBoost: SHAP init 537.6 ms; SHAP single mean 9.61 ms (p95 9.91 ms); LIME mean 81.86 ms (p95 90.02 ms).
- Wearable RF: SHAP init 112.3 ms; SHAP single mean 94.69 ms (p95 98.60 ms); LIME mean 30.41 ms (p95 31.57 ms).

## 9. Generated figures
`results/figures/phase5/` includes SHAP global bars/beeswarms, SHAP waterfalls (TP/TN/FP/FN/near-threshold where available), LIME plots, agreement, stability, fidelity, latency (PNG+SVG).

## 10. Limitations
- PTB-XL MI proxy only; no post-discharge ACS deterioration prediction.
- No clinician validation, no NHK data, no AD8232 wearable clinical validation.
- Validation-set explanations are exploratory; test fold not used.
- SHAP/LIME are model attributions, not physiological causation.
- LIME fidelity was poor for clinical model in this setup (local surrogate mismatch); treat as directional local evidence only.
- Fast profile used small explanation sample sizes for demo speed.
