# Phase 4 research results

Experiment: `phase4-fast-20261218`  
Generated: 2026-12-18T13:05:02Z  
Git commit at freeze: `09b7a4f1de8e232487e64d5ee0562ee56a10bfa7`  
Manifest SHA-256: `687e65014f60a30648333d18ebd6e9f488770ca091939a025d5da5ac552a788e`

> **Research boundary.** PTB-XL MI classification is a retrospective research proxy for ECG-based
> assessment. These scores do not predict post-discharge ACS deterioration, readmission or mortality.
> Pathway B is a single-lead technical feasibility study, not a clinically validated wearable diagnostic.

## 1. Readiness and authorisation

- Readiness gate: **PASS** (evidence: `documentation/evidence/phase2-phase3/phase4_readiness_check.txt`).
- Training authorised at: 2026-12-18T18:03:13+0530 by User Phase 4 task brief (explicit authorisation after readiness verification).
- Authorisation scope: Comparative training of LR, RF, XGBoost and MLP on Pathways A and B; validation threshold selection; frozen held-out evaluation.
- Execution profile: `fast` with 3 search iterations, 3 grouped-CV splits and 200 bootstrap repetitions.
- Frozen before fold 10 access: **yes**.

## 2. Dataset and partitions

| Item | Value |
|---|---|
| Dataset | PTB-XL 1.0.3, processed v1 |
| Cohort | in_primary_mi_vs_rest == True |
| Label | label_mi_primary (MI likelihood >= 50 vs diagnostic non-MI) |
| Training folds | 1, 2, 3, 4, 5, 6, 7, 8 |
| Validation fold | 9 |
| Held-out fold | 10 |
| Pathway A features | 397 |
| Pathway B features | 45 |

The Phase 2–3 gate reproduced 21,799 source records, 19,920 eligible primary-cohort records, 17,531 unique
patients, 4,132 MI and 15,788 non-MI records, with 15,901 / 2,009 / 2,010 train / validation / test records
and zero patients spanning partitions. Full provenance is in
`documentation/evidence/opencode-handover-audit.md`.

## 3. Methodology

- Model families: logistic_regression, random_forest, xgboost, mlp.
- Cross-validation: GroupKFold over official folds 1-8, grouped by patient; patient grouping is verified at runtime.
- Preprocessing: schema validation, median imputation with indicators, conditional StandardScaler, conditional training-fold sampler, training-OOF Platt calibration.
- Threshold rule: On validation fold 9 only, maximise specificity subject to recall >= 0.85, specificity >= 0.10 and predicted positive rate <= 0.90; report recall_target_met when infeasible.
- Selection rule: Before fold 10 was read: among validation models with recall >= 0.85, specificity >= 0.10 and predicted positive rate <= 0.90, maximise ROC-AUC, then specificity, average precision, F1, observed inference speed and interpretability rank (LR > RF > XGBoost > MLP). If no model meets recall, report the shortfall and choose the safe model with the largest recall + specificity; never lower the target after seeing test results.
- Confidence intervals: patient-clustered percentile bootstrap with replacement at patient_id level.
- MLP early stopping is disabled because scikit-learn's internal split can separate recordings from one
  patient.
- SMOTE is restricted to the linear reference model; tree and MLP searches compare only real-record
  strategies because interpolating physiological ECG features can create implausible combinations.

## 4. Cross-validation results

### Grouped-CV performance

| pathway | model_family | roc_auc | average_precision | recall | specificity | f1 |
|---|---|---|---|---|---|---|
| A_multilead | dummy_majority | 0.5000 | 0.2079 | 0.0000 | 1.0000 | 0.0000 |
| A_multilead | dummy_stratified | 0.4994 | 0.2077 | 0.2072 | 0.7917 | 0.2071 |
| A_multilead | logistic_regression | 0.9348 | 0.8197 | 0.8590 | 0.8740 | 0.7345 |
| A_multilead | mlp | 0.9236 | 0.8042 | 0.8663 | 0.8476 | 0.7081 |
| A_multilead | random_forest | 0.9623 | 0.8867 | 0.8860 | 0.9050 | 0.7883 |
| A_multilead | xgboost | 0.9651 | 0.8974 | 0.8733 | 0.9220 | 0.8046 |
| B_single_lead | dummy_majority | 0.5000 | 0.2079 | 0.0000 | 1.0000 | 0.0000 |
| B_single_lead | dummy_stratified | 0.4994 | 0.2077 | 0.2072 | 0.7917 | 0.2071 |
| B_single_lead | logistic_regression | 0.8215 | 0.5854 | 0.8113 | 0.6739 | 0.5314 |
| B_single_lead | mlp | 0.8133 | 0.5963 | 0.7834 | 0.6807 | 0.5223 |
| B_single_lead | random_forest | 0.8387 | 0.6357 | 0.8342 | 0.6681 | 0.5385 |
| B_single_lead | xgboost | 0.8409 | 0.6483 | 0.8273 | 0.6784 | 0.5421 |

## 5. Validation results and frozen thresholds

### Validation performance

| pathway | model_family | roc_auc | average_precision | recall | specificity | f1 |
|---|---|---|---|---|---|---|
| A_multilead | dummy_majority | 0.5000 | 0.2051 | 0.0000 | 1.0000 | 0.0000 |
| A_multilead | dummy_stratified | 0.4848 | 0.2007 | 0.1869 | 0.7827 | 0.1842 |
| A_multilead | logistic_regression | 0.9312 | 0.7983 | 0.8568 | 0.8666 | 0.7219 |
| A_multilead | mlp | 0.9095 | 0.7911 | 0.8519 | 0.8265 | 0.6750 |
| A_multilead | random_forest | 0.9526 | 0.8565 | 0.8519 | 0.8879 | 0.7452 |
| A_multilead | xgboost | 0.9590 | 0.8844 | 0.8519 | 0.9098 | 0.7740 |
| B_single_lead | dummy_majority | 0.5000 | 0.2051 | 0.0000 | 1.0000 | 0.0000 |
| B_single_lead | dummy_stratified | 0.4848 | 0.2007 | 0.1869 | 0.7827 | 0.1842 |
| B_single_lead | logistic_regression | 0.8495 | 0.6323 | 0.8519 | 0.6913 | 0.5589 |
| B_single_lead | mlp | 0.8457 | 0.6387 | 0.8544 | 0.6399 | 0.5258 |
| B_single_lead | random_forest | 0.8601 | 0.6659 | 0.8519 | 0.6562 | 0.5351 |
| B_single_lead | xgboost | 0.8558 | 0.6672 | 0.8519 | 0.6750 | 0.5476 |

### Selected thresholds

| model_id | pathway | family | threshold | calibration |
|---|---|---|---|---|
| A_multilead__dummy_majority__v1 | A_multilead | dummy_majority | 0.5000 | none |
| A_multilead__dummy_stratified__v1 | A_multilead | dummy_stratified | 0.5000 | none |
| A_multilead__logistic_regression__v1 | A_multilead | logistic_regression | 0.1968 | platt_logit |
| A_multilead__mlp__v1 | A_multilead | mlp | 0.1480 | platt_logit |
| A_multilead__random_forest__v1 | A_multilead | random_forest | 0.2676 | platt_logit |
| A_multilead__xgboost__v1 | A_multilead | xgboost | 0.2614 | platt_logit |
| B_single_lead__dummy_majority__v1 | B_single_lead | dummy_majority | 0.5000 | none |
| B_single_lead__dummy_stratified__v1 | B_single_lead | dummy_stratified | 0.5000 | none |
| B_single_lead__logistic_regression__v1 | B_single_lead | logistic_regression | 0.1656 | platt_logit |
| B_single_lead__mlp__v1 | B_single_lead | mlp | 0.1685 | platt_logit |
| B_single_lead__random_forest__v1 | B_single_lead | random_forest | 0.1509 | platt_logit |
| B_single_lead__xgboost__v1 | B_single_lead | xgboost | 0.1495 | platt_logit |

## 6. Held-out test performance

### All frozen models on fold 10

| pathway | model_family | accuracy | precision | recall | specificity | f1 | roc_auc | average_precision | pr_auc | brier | tp | tn | fp | fn | threshold |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_multilead | dummy_majority | 0.7940 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 0.5000 | 0.2060 | 0.6030 | 0.2060 | 0 | 1596 | 0 | 414 | 0.5000 |
| A_multilead | dummy_stratified | 0.6726 | 0.2123 | 0.2174 | 0.7907 | 0.2148 | 0.5041 | 0.2073 | 0.2954 | 0.3274 | 90 | 1262 | 334 | 324 | 0.5000 |
| A_multilead | logistic_regression | 0.8552 | 0.6073 | 0.8406 | 0.8590 | 0.7052 | 0.9246 | 0.7888 | 0.7884 | 0.0821 | 348 | 1371 | 225 | 66 | 0.1968 |
| A_multilead | mlp | 0.8433 | 0.5843 | 0.8285 | 0.8471 | 0.6853 | 0.9060 | 0.7846 | 0.7916 | 0.0830 | 343 | 1352 | 244 | 71 | 0.1480 |
| A_multilead | random_forest | 0.8861 | 0.6775 | 0.8527 | 0.8947 | 0.7551 | 0.9529 | 0.8616 | 0.8622 | 0.0668 | 353 | 1428 | 168 | 61 | 0.2676 |
| A_multilead | xgboost | 0.9025 | 0.7243 | 0.8502 | 0.9160 | 0.7822 | 0.9588 | 0.8742 | 0.8741 | 0.0632 | 352 | 1462 | 134 | 62 | 0.2614 |
| B_single_lead | dummy_majority | 0.7940 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 0.5000 | 0.2060 | 0.6030 | 0.2060 | 0 | 1596 | 0 | 414 | 0.5000 |
| B_single_lead | dummy_stratified | 0.6726 | 0.2123 | 0.2174 | 0.7907 | 0.2148 | 0.5041 | 0.2073 | 0.2954 | 0.3274 | 90 | 1262 | 334 | 324 | 0.5000 |
| B_single_lead | logistic_regression | 0.6925 | 0.3789 | 0.7705 | 0.6723 | 0.5080 | 0.8109 | 0.5451 | 0.5430 | 0.1262 | 319 | 1073 | 523 | 95 | 0.1656 |
| B_single_lead | mlp | 0.6940 | 0.3859 | 0.8213 | 0.6610 | 0.5251 | 0.8176 | 0.5797 | 0.5779 | 0.1228 | 340 | 1055 | 541 | 74 | 0.1685 |
| B_single_lead | random_forest | 0.6980 | 0.3884 | 0.8116 | 0.6685 | 0.5254 | 0.8260 | 0.6002 | 0.5996 | 0.1199 | 336 | 1067 | 529 | 78 | 0.1509 |
| B_single_lead | xgboost | 0.7040 | 0.3929 | 0.8019 | 0.6786 | 0.5274 | 0.8314 | 0.6190 | 0.6184 | 0.1173 | 332 | 1083 | 513 | 82 | 0.1495 |

Primary configurations meeting the recall target: **2/8**. Primary configurations meeting the ROC-AUC target: **4/8**.

## 7. Calibration and uncertainty

### Calibration diagnostics

| model_id | brier | ece | calibration_intercept | calibration_slope |
|---|---|---|---|---|
| A_multilead__dummy_majority__v1 | 0.2060 | 0.2060 | -0.0070 | 0.0972 |
| A_multilead__dummy_stratified__v1 | 0.3274 | 0.3274 | -1.3356 | 0.0017 |
| A_multilead__logistic_regression__v1 | 0.0821 | 0.0150 | -0.0366 | 0.9403 |
| A_multilead__mlp__v1 | 0.0830 | 0.0167 | 0.1837 | 1.0093 |
| A_multilead__random_forest__v1 | 0.0668 | 0.0218 | 0.0005 | 0.9016 |
| A_multilead__xgboost__v1 | 0.0632 | 0.0101 | 0.0639 | 1.0127 |
| B_single_lead__dummy_majority__v1 | 0.2060 | 0.2060 | -0.0070 | 0.0972 |
| B_single_lead__dummy_stratified__v1 | 0.3274 | 0.3274 | -1.3356 | 0.0017 |
| B_single_lead__logistic_regression__v1 | 0.1262 | 0.0203 | -0.0520 | 0.9256 |
| B_single_lead__mlp__v1 | 0.1228 | 0.0209 | 0.1135 | 1.1138 |
| B_single_lead__random_forest__v1 | 0.1199 | 0.0162 | -0.0862 | 0.9301 |
| B_single_lead__xgboost__v1 | 0.1173 | 0.0116 | 0.0101 | 0.9717 |

### Patient-clustered bootstrap intervals

| model_id | metric | point | ci_low | ci_high | n_boot | n_valid |
|---|---|---|---|---|---|---|
| A_multilead__logistic_regression__v1 | roc_auc | 0.9246 | 0.9082 | 0.9397 | 200 | 200 |
| A_multilead__logistic_regression__v1 | recall | 0.8406 | 0.8009 | 0.8748 | 200 | 200 |
| A_multilead__logistic_regression__v1 | specificity | 0.8590 | 0.8412 | 0.8792 | 200 | 200 |
| A_multilead__logistic_regression__v1 | f1 | 0.7052 | 0.6674 | 0.7442 | 200 | 200 |
| A_multilead__logistic_regression__v1 | average_precision | 0.7888 | 0.7482 | 0.8341 | 200 | 200 |
| A_multilead__mlp__v1 | roc_auc | 0.9060 | 0.8904 | 0.9244 | 200 | 200 |
| A_multilead__mlp__v1 | recall | 0.8285 | 0.7974 | 0.8648 | 200 | 200 |
| A_multilead__mlp__v1 | specificity | 0.8471 | 0.8266 | 0.8646 | 200 | 200 |
| A_multilead__mlp__v1 | f1 | 0.6853 | 0.6451 | 0.7201 | 200 | 200 |
| A_multilead__mlp__v1 | average_precision | 0.7846 | 0.7451 | 0.8261 | 200 | 200 |
| A_multilead__random_forest__v1 | roc_auc | 0.9529 | 0.9425 | 0.9628 | 200 | 200 |
| A_multilead__random_forest__v1 | recall | 0.8527 | 0.8123 | 0.8897 | 200 | 200 |
| A_multilead__random_forest__v1 | specificity | 0.8947 | 0.8813 | 0.9123 | 200 | 200 |
| A_multilead__random_forest__v1 | f1 | 0.7551 | 0.7177 | 0.7883 | 200 | 200 |
| A_multilead__random_forest__v1 | average_precision | 0.8616 | 0.8281 | 0.8909 | 200 | 200 |
| A_multilead__xgboost__v1 | roc_auc | 0.9588 | 0.9494 | 0.9675 | 200 | 200 |
| A_multilead__xgboost__v1 | recall | 0.8502 | 0.8121 | 0.8802 | 200 | 200 |
| A_multilead__xgboost__v1 | specificity | 0.9160 | 0.9033 | 0.9321 | 200 | 200 |
| A_multilead__xgboost__v1 | f1 | 0.7822 | 0.7487 | 0.8115 | 200 | 200 |
| A_multilead__xgboost__v1 | average_precision | 0.8742 | 0.8450 | 0.9033 | 200 | 200 |
| B_single_lead__logistic_regression__v1 | roc_auc | 0.8109 | 0.7835 | 0.8363 | 200 | 200 |
| B_single_lead__logistic_regression__v1 | recall | 0.7705 | 0.7282 | 0.8009 | 200 | 200 |
| B_single_lead__logistic_regression__v1 | specificity | 0.6723 | 0.6490 | 0.6966 | 200 | 200 |
| B_single_lead__logistic_regression__v1 | f1 | 0.5080 | 0.4647 | 0.5433 | 200 | 200 |
| B_single_lead__logistic_regression__v1 | average_precision | 0.5451 | 0.4917 | 0.6039 | 200 | 200 |
| B_single_lead__mlp__v1 | roc_auc | 0.8176 | 0.7912 | 0.8444 | 200 | 200 |
| B_single_lead__mlp__v1 | recall | 0.8213 | 0.7762 | 0.8572 | 200 | 200 |
| B_single_lead__mlp__v1 | specificity | 0.6610 | 0.6392 | 0.6906 | 200 | 200 |
| B_single_lead__mlp__v1 | f1 | 0.5251 | 0.4843 | 0.5648 | 200 | 200 |
| B_single_lead__mlp__v1 | average_precision | 0.5797 | 0.5175 | 0.6373 | 200 | 200 |
| B_single_lead__random_forest__v1 | roc_auc | 0.8260 | 0.7991 | 0.8501 | 200 | 200 |
| B_single_lead__random_forest__v1 | recall | 0.8116 | 0.7685 | 0.8491 | 200 | 200 |
| B_single_lead__random_forest__v1 | specificity | 0.6685 | 0.6454 | 0.6970 | 200 | 200 |
| B_single_lead__random_forest__v1 | f1 | 0.5254 | 0.4797 | 0.5632 | 200 | 200 |
| B_single_lead__random_forest__v1 | average_precision | 0.6002 | 0.5436 | 0.6600 | 200 | 200 |
| B_single_lead__xgboost__v1 | roc_auc | 0.8314 | 0.8048 | 0.8544 | 200 | 200 |
| B_single_lead__xgboost__v1 | recall | 0.8019 | 0.7566 | 0.8407 | 200 | 200 |
| B_single_lead__xgboost__v1 | specificity | 0.6786 | 0.6583 | 0.7049 | 200 | 200 |
| B_single_lead__xgboost__v1 | f1 | 0.5274 | 0.4851 | 0.5655 | 200 | 200 |
| B_single_lead__xgboost__v1 | average_precision | 0.6190 | 0.5613 | 0.6710 | 200 | 200 |

Paired patient-clustered comparisons with intervals excluding zero: **18/30** reported model/metric combinations; small point-estimate differences are not treated as superiority.

### Selected paired comparisons

| pathway | metric | ci_low | ci_high | significant_by_ci |
|---|---|---|---|---|
| A_multilead | roc_auc | 0.0222 | 0.0445 | True |
| A_multilead | recall | -0.0169 | 0.0420 | False |
| A_multilead | specificity | 0.0409 | 0.0694 | True |
| A_multilead | roc_auc | 0.0386 | 0.0664 | True |
| A_multilead | recall | -0.0172 | 0.0460 | False |
| A_multilead | specificity | 0.0521 | 0.0865 | True |
| A_multilead | roc_auc | 0.0015 | 0.0107 | True |
| A_multilead | recall | -0.0277 | 0.0250 | False |
| A_multilead | specificity | 0.0105 | 0.0314 | True |
| B_single_lead | roc_auc | 0.0042 | 0.0257 | True |
| B_single_lead | recall | 0.0124 | 0.0661 | True |
| B_single_lead | specificity | -0.0196 | 0.0118 | False |
| B_single_lead | roc_auc | -0.0054 | 0.0182 | False |
| B_single_lead | recall | -0.0426 | 0.0196 | False |
| B_single_lead | specificity | -0.0121 | 0.0253 | False |
| B_single_lead | roc_auc | -0.0113 | -0.0000 | True |
| B_single_lead | recall | -0.0124 | 0.0317 | False |
| B_single_lead | specificity | -0.0240 | 0.0026 | False |

## 7a. Descriptive subgroups

### Held-out subgroup estimates

| model_id | subgroup | level | n | roc_auc | recall | specificity | roc_auc_ci_low | roc_auc_ci_high |
|---|---|---|---|---|---|---|---|---|
| A_multilead__dummy_majority__v1 | sex | male | 1035 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | sex | female | 975 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | age_band | 51-60 | 382 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | age_band | <=50 | 530 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | age_band | 61-70 | 442 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | age_band | >70 | 656 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | signal_quality_class | good | 1470 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_majority__v1 | signal_quality_class | acceptable | 524 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| A_multilead__dummy_stratified__v1 | sex | male | 1035 | 0.5012 | 0.2212 | 0.7812 | 0.4677 | 0.5244 |
| A_multilead__dummy_stratified__v1 | sex | female | 975 | 0.5066 | 0.2128 | 0.8005 | 0.4779 | 0.5371 |
| A_multilead__dummy_stratified__v1 | age_band | 51-60 | 382 | 0.5241 | 0.2419 | 0.8063 | 0.4743 | 0.5928 |
| A_multilead__dummy_stratified__v1 | age_band | <=50 | 530 | 0.4832 | 0.1852 | 0.7813 | 0.4245 | 0.5591 |
| A_multilead__dummy_stratified__v1 | age_band | 61-70 | 442 | 0.4891 | 0.1839 | 0.7944 | 0.4515 | 0.5358 |
| A_multilead__dummy_stratified__v1 | age_band | >70 | 656 | 0.5070 | 0.2269 | 0.7871 | 0.4738 | 0.5393 |
| A_multilead__dummy_stratified__v1 | signal_quality_class | good | 1470 | 0.5129 | 0.2300 | 0.7957 | 0.4888 | 0.5388 |
| A_multilead__dummy_stratified__v1 | signal_quality_class | acceptable | 524 | 0.4786 | 0.1818 | 0.7754 | 0.4446 | 0.5223 |
| A_multilead__logistic_regression__v1 | sex | male | 1035 | 0.9395 | 0.8673 | 0.8677 | 0.9194 | 0.9581 |
| A_multilead__logistic_regression__v1 | sex | female | 975 | 0.9064 | 0.8085 | 0.8501 | 0.8806 | 0.9293 |
| A_multilead__logistic_regression__v1 | age_band | 51-60 | 382 | 0.9148 | 0.7903 | 0.8688 | 0.8744 | 0.9449 |
| A_multilead__logistic_regression__v1 | age_band | <=50 | 530 | 0.9685 | 0.7407 | 0.9503 | 0.9335 | 0.9829 |
| A_multilead__logistic_regression__v1 | age_band | 61-70 | 442 | 0.9287 | 0.8621 | 0.8592 | 0.8958 | 0.9542 |
| A_multilead__logistic_regression__v1 | age_band | >70 | 656 | 0.8780 | 0.8571 | 0.7416 | 0.8430 | 0.9057 |
| A_multilead__logistic_regression__v1 | signal_quality_class | good | 1470 | 0.9281 | 0.8533 | 0.8684 | 0.9128 | 0.9433 |
| A_multilead__logistic_regression__v1 | signal_quality_class | acceptable | 524 | 0.9159 | 0.8091 | 0.8454 | 0.8884 | 0.9432 |
| A_multilead__mlp__v1 | sex | male | 1035 | 0.9150 | 0.8363 | 0.8541 | 0.8902 | 0.9310 |
| A_multilead__mlp__v1 | sex | female | 975 | 0.8955 | 0.8191 | 0.8399 | 0.8731 | 0.9211 |
| A_multilead__mlp__v1 | age_band | 51-60 | 382 | 0.9328 | 0.8387 | 0.8719 | 0.8930 | 0.9652 |
| A_multilead__mlp__v1 | age_band | <=50 | 530 | 0.9279 | 0.8148 | 0.9364 | 0.8452 | 0.9884 |
| A_multilead__mlp__v1 | age_band | 61-70 | 442 | 0.9070 | 0.8391 | 0.8394 | 0.8677 | 0.9353 |
| A_multilead__mlp__v1 | age_band | >70 | 656 | 0.8561 | 0.8235 | 0.7273 | 0.8170 | 0.8847 |
| A_multilead__mlp__v1 | signal_quality_class | good | 1470 | 0.9188 | 0.8433 | 0.8607 | 0.8994 | 0.9372 |
| A_multilead__mlp__v1 | signal_quality_class | acceptable | 524 | 0.8722 | 0.7909 | 0.8188 | 0.8362 | 0.9082 |
| A_multilead__random_forest__v1 | sex | male | 1035 | 0.9641 | 0.8805 | 0.9061 | 0.9542 | 0.9758 |
| A_multilead__random_forest__v1 | sex | female | 975 | 0.9391 | 0.8191 | 0.8831 | 0.9232 | 0.9553 |
| A_multilead__random_forest__v1 | age_band | 51-60 | 382 | 0.9392 | 0.7581 | 0.9094 | 0.9015 | 0.9680 |
| A_multilead__random_forest__v1 | age_band | <=50 | 530 | 0.9853 | 0.8519 | 0.9682 | 0.9567 | 0.9927 |
| A_multilead__random_forest__v1 | age_band | 61-70 | 442 | 0.9458 | 0.8391 | 0.8930 | 0.9204 | 0.9680 |
| A_multilead__random_forest__v1 | age_band | >70 | 656 | 0.9234 | 0.8824 | 0.7967 | 0.9011 | 0.9449 |
| A_multilead__random_forest__v1 | signal_quality_class | good | 1470 | 0.9586 | 0.8667 | 0.9000 | 0.9490 | 0.9695 |
| A_multilead__random_forest__v1 | signal_quality_class | acceptable | 524 | 0.9397 | 0.8182 | 0.8889 | 0.9236 | 0.9565 |
| A_multilead__xgboost__v1 | sex | male | 1035 | 0.9670 | 0.8850 | 0.9258 | 0.9550 | 0.9749 |
| A_multilead__xgboost__v1 | sex | female | 975 | 0.9481 | 0.8085 | 0.9060 | 0.9332 | 0.9624 |
| A_multilead__xgboost__v1 | age_band | 51-60 | 382 | 0.9556 | 0.8226 | 0.9219 | 0.9263 | 0.9764 |
| A_multilead__xgboost__v1 | age_band | <=50 | 530 | 0.9768 | 0.8148 | 0.9761 | 0.9345 | 0.9915 |
| A_multilead__xgboost__v1 | age_band | 61-70 | 442 | 0.9575 | 0.8506 | 0.9183 | 0.9377 | 0.9777 |
| A_multilead__xgboost__v1 | age_band | >70 | 656 | 0.9272 | 0.8613 | 0.8373 | 0.9045 | 0.9455 |
| A_multilead__xgboost__v1 | signal_quality_class | good | 1470 | 0.9626 | 0.8633 | 0.9179 | 0.9544 | 0.9720 |
| A_multilead__xgboost__v1 | signal_quality_class | acceptable | 524 | 0.9505 | 0.8182 | 0.9155 | 0.9307 | 0.9683 |
| B_single_lead__dummy_majority__v1 | sex | male | 1035 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | sex | female | 975 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | age_band | 51-60 | 382 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | age_band | <=50 | 530 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | age_band | 61-70 | 442 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | age_band | >70 | 656 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | signal_quality_class | good | 1565 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | signal_quality_class | acceptable | 395 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_majority__v1 | signal_quality_class | poor | 50 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 0.5000 |
| B_single_lead__dummy_stratified__v1 | sex | male | 1035 | 0.5012 | 0.2212 | 0.7812 | 0.4677 | 0.5244 |
| B_single_lead__dummy_stratified__v1 | sex | female | 975 | 0.5066 | 0.2128 | 0.8005 | 0.4779 | 0.5371 |
| B_single_lead__dummy_stratified__v1 | age_band | 51-60 | 382 | 0.5241 | 0.2419 | 0.8063 | 0.4743 | 0.5928 |
| B_single_lead__dummy_stratified__v1 | age_band | <=50 | 530 | 0.4832 | 0.1852 | 0.7813 | 0.4245 | 0.5591 |
| B_single_lead__dummy_stratified__v1 | age_band | 61-70 | 442 | 0.4891 | 0.1839 | 0.7944 | 0.4515 | 0.5358 |
| B_single_lead__dummy_stratified__v1 | age_band | >70 | 656 | 0.5070 | 0.2269 | 0.7871 | 0.4738 | 0.5393 |
| B_single_lead__dummy_stratified__v1 | signal_quality_class | good | 1565 | 0.5055 | 0.2230 | 0.7880 | 0.4798 | 0.5328 |
| B_single_lead__dummy_stratified__v1 | signal_quality_class | acceptable | 395 | 0.5047 | 0.2020 | 0.8074 | 0.4578 | 0.5389 |
| B_single_lead__dummy_stratified__v1 | signal_quality_class | poor | 50 | 0.4762 | 0.2105 | 0.7419 | 0.3746 | 0.6042 |
| B_single_lead__logistic_regression__v1 | sex | male | 1035 | 0.8356 | 0.8230 | 0.6823 | 0.8033 | 0.8597 |
| B_single_lead__logistic_regression__v1 | sex | female | 975 | 0.7799 | 0.7074 | 0.6620 | 0.7333 | 0.8102 |
| B_single_lead__logistic_regression__v1 | age_band | 51-60 | 382 | 0.7190 | 0.5968 | 0.6562 | 0.6547 | 0.7971 |
| B_single_lead__logistic_regression__v1 | age_band | <=50 | 530 | 0.9144 | 0.7407 | 0.8787 | 0.8361 | 0.9634 |
| B_single_lead__logistic_regression__v1 | age_band | 61-70 | 442 | 0.7876 | 0.7931 | 0.6028 | 0.7334 | 0.8293 |
| B_single_lead__logistic_regression__v1 | age_band | >70 | 656 | 0.7373 | 0.8109 | 0.4952 | 0.6963 | 0.7706 |
| B_single_lead__logistic_regression__v1 | signal_quality_class | good | 1565 | 0.8114 | 0.7331 | 0.7132 | 0.7853 | 0.8394 |
| B_single_lead__logistic_regression__v1 | signal_quality_class | acceptable | 395 | 0.8009 | 0.8384 | 0.5541 | 0.7532 | 0.8560 |
| B_single_lead__logistic_regression__v1 | signal_quality_class | poor | 50 | 0.7759 | 1.0000 | 0.1290 | 0.6649 | 0.9006 |
| B_single_lead__mlp__v1 | sex | male | 1035 | 0.8453 | 0.8761 | 0.6564 | 0.8146 | 0.8718 |
| B_single_lead__mlp__v1 | sex | female | 975 | 0.7863 | 0.7553 | 0.6658 | 0.7315 | 0.8155 |
| B_single_lead__mlp__v1 | age_band | 51-60 | 382 | 0.7810 | 0.8065 | 0.6531 | 0.7179 | 0.8533 |
| B_single_lead__mlp__v1 | age_band | <=50 | 530 | 0.8952 | 0.8519 | 0.8429 | 0.7700 | 0.9616 |
| B_single_lead__mlp__v1 | age_band | 61-70 | 442 | 0.8074 | 0.8046 | 0.6028 | 0.7536 | 0.8476 |
| B_single_lead__mlp__v1 | age_band | >70 | 656 | 0.7342 | 0.8277 | 0.4976 | 0.7013 | 0.7645 |
| B_single_lead__mlp__v1 | signal_quality_class | good | 1565 | 0.8192 | 0.7973 | 0.7053 | 0.7980 | 0.8467 |
| B_single_lead__mlp__v1 | signal_quality_class | acceptable | 395 | 0.7936 | 0.8687 | 0.5236 | 0.7467 | 0.8465 |
| B_single_lead__mlp__v1 | signal_quality_class | poor | 50 | 0.8285 | 0.9474 | 0.1613 | 0.7152 | 0.9274 |
| B_single_lead__random_forest__v1 | sex | male | 1035 | 0.8418 | 0.8717 | 0.6465 | 0.8116 | 0.8708 |
| B_single_lead__random_forest__v1 | sex | female | 975 | 0.8072 | 0.7394 | 0.6912 | 0.7639 | 0.8355 |
| B_single_lead__random_forest__v1 | age_band | 51-60 | 382 | 0.7627 | 0.6935 | 0.6969 | 0.7063 | 0.8410 |
| B_single_lead__random_forest__v1 | age_band | <=50 | 530 | 0.8902 | 0.7778 | 0.8688 | 0.7991 | 0.9468 |
| B_single_lead__random_forest__v1 | age_band | 61-70 | 442 | 0.8000 | 0.8046 | 0.5887 | 0.7438 | 0.8501 |
| B_single_lead__random_forest__v1 | age_band | >70 | 656 | 0.7528 | 0.8487 | 0.4737 | 0.7124 | 0.7829 |
| B_single_lead__random_forest__v1 | signal_quality_class | good | 1565 | 0.8303 | 0.7973 | 0.7084 | 0.8075 | 0.8551 |
| B_single_lead__random_forest__v1 | signal_quality_class | acceptable | 395 | 0.7978 | 0.8182 | 0.5473 | 0.7591 | 0.8553 |
| B_single_lead__random_forest__v1 | signal_quality_class | poor | 50 | 0.8149 | 1.0000 | 0.1935 | 0.6984 | 0.9123 |
| B_single_lead__xgboost__v1 | sex | male | 1035 | 0.8492 | 0.8363 | 0.6650 | 0.8197 | 0.8789 |
| B_single_lead__xgboost__v1 | sex | female | 975 | 0.8102 | 0.7606 | 0.6925 | 0.7675 | 0.8371 |
| B_single_lead__xgboost__v1 | age_band | 51-60 | 382 | 0.7523 | 0.6613 | 0.6844 | 0.6963 | 0.8322 |
| B_single_lead__xgboost__v1 | age_band | <=50 | 530 | 0.8990 | 0.7778 | 0.8827 | 0.8160 | 0.9501 |
| B_single_lead__xgboost__v1 | age_band | 61-70 | 442 | 0.8161 | 0.8276 | 0.5944 | 0.7694 | 0.8637 |
| B_single_lead__xgboost__v1 | age_band | >70 | 656 | 0.7662 | 0.8319 | 0.5000 | 0.7267 | 0.8016 |
| B_single_lead__xgboost__v1 | signal_quality_class | good | 1565 | 0.8320 | 0.7838 | 0.7179 | 0.8064 | 0.8550 |
| B_single_lead__xgboost__v1 | signal_quality_class | acceptable | 395 | 0.8177 | 0.8182 | 0.5608 | 0.7745 | 0.8673 |
| B_single_lead__xgboost__v1 | signal_quality_class | poor | 50 | 0.8421 | 1.0000 | 0.1935 | 0.7287 | 0.9244 |

Subgroup rows with insufficient samples: **18**; single-class rows where uncertainty is undefined: **24**.

## 8. Confusion matrices

- `A_multilead__dummy_majority__v1` (A_multilead / dummy_majority, threshold 0.500): TN=1596, FP=0, FN=414, TP=0.
- `A_multilead__dummy_stratified__v1` (A_multilead / dummy_stratified, threshold 0.500): TN=1262, FP=334, FN=324, TP=90.
- `A_multilead__logistic_regression__v1` (A_multilead / logistic_regression, threshold 0.197): TN=1371, FP=225, FN=66, TP=348.
- `A_multilead__mlp__v1` (A_multilead / mlp, threshold 0.148): TN=1352, FP=244, FN=71, TP=343.
- `A_multilead__random_forest__v1` (A_multilead / random_forest, threshold 0.268): TN=1428, FP=168, FN=61, TP=353.
- `A_multilead__xgboost__v1` (A_multilead / xgboost, threshold 0.261): TN=1462, FP=134, FN=62, TP=352.
- `B_single_lead__dummy_majority__v1` (B_single_lead / dummy_majority, threshold 0.500): TN=1596, FP=0, FN=414, TP=0.
- `B_single_lead__dummy_stratified__v1` (B_single_lead / dummy_stratified, threshold 0.500): TN=1262, FP=334, FN=324, TP=90.
- `B_single_lead__logistic_regression__v1` (B_single_lead / logistic_regression, threshold 0.166): TN=1073, FP=523, FN=95, TP=319.
- `B_single_lead__mlp__v1` (B_single_lead / mlp, threshold 0.168): TN=1055, FP=541, FN=74, TP=340.
- `B_single_lead__random_forest__v1` (B_single_lead / random_forest, threshold 0.151): TN=1067, FP=529, FN=78, TP=336.
- `B_single_lead__xgboost__v1` (B_single_lead / xgboost, threshold 0.149): TN=1083, FP=513, FN=82, TP=332.

## 9. Preferred models

| Role | Model | Validation ROC-AUC | Validation recall | Validation specificity | Target met | Fallback |
|---|---|---|---|---|---|---|
| Clinical multi-lead | A_multilead__xgboost__v1 | 0.9590 | 0.8519 | 0.9098 | True | False |
| Wearable-compatible single-lead | B_single_lead__random_forest__v1 | 0.8601 | 0.8519 | 0.6562 | True | False |

The deployment wearable model is from Pathway B only: `B_single_lead__random_forest__v1`.

## 10. Computational performance

| Model | Training s | Loading ms | Single-record ms | P95 ms | Batch ms/record | Artifact bytes |
|---|---|---|---|---|---|---|
| A_multilead__dummy_majority__v1 | 1.4678 | 1.74 | 7.407 | 9.215 | 0.006 | 6591 |
| A_multilead__dummy_stratified__v1 | 1.4581 | 1.38 | 7.350 | 7.500 | 0.005 | 6583 |
| A_multilead__logistic_regression__v1 | 10.6803 | 2.38 | 7.417 | 7.489 | 0.007 | 21171 |
| A_multilead__mlp__v1 | 52.8218 | 5.30 | 7.416 | 7.490 | 0.006 | 562098 |
| A_multilead__random_forest__v1 | 702.5124 | 86.19 | 14.136 | 14.528 | 0.037 | 9080716 |
| A_multilead__xgboost__v1 | 129.0685 | 7.44 | 7.544 | 7.635 | 0.009 | 343262 |
| B_single_lead__dummy_majority__v1 | 0.3254 | 1.02 | 1.496 | 1.548 | 0.001 | 1838 |
| B_single_lead__dummy_stratified__v1 | 0.3258 | 0.58 | 1.487 | 1.560 | 0.001 | 1830 |
| B_single_lead__logistic_regression__v1 | 1.1562 | 0.67 | 1.562 | 1.594 | 0.001 | 3926 |
| B_single_lead__mlp__v1 | 24.2438 | 1.95 | 1.573 | 1.632 | 0.001 | 74369 |
| B_single_lead__random_forest__v1 | 97.0422 | 70.03 | 8.131 | 8.271 | 0.024 | 9458068 |
| B_single_lead__xgboost__v1 | 8.1246 | 3.30 | 1.559 | 1.666 | 0.002 | 134407 |

These are model-only local timings; the three-second end-to-end alert target requires system integration and
is not evaluated here.

## 11. Error analysis and subgroups

- Descriptive error-analysis rows: 240; subgroup-analysis rows: 144.
- Analyses are descriptive and were not used to retune frozen models or thresholds.
- No diagnostic subgroup field was used as a predictive input.
- MI territory information is not available as a separate field in the frozen feature tables; this is
  as a limitation rather than inferred from diagnostic codes.

### Held-out false-negative/positive counts by subgroup

| model_id | pathway | error | subgroup | level | count |
|---|---|---|---|---|---|
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | sex | male | 226 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | sex | female | 188 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | age_band | 51-60 | 62 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | age_band | <=50 | 27 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | age_band | 61-70 | 87 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | age_band | >70 | 238 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | sex | male | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | sex | female | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | age_band | 51-60 | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | age_band | <=50 | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | age_band | 61-70 | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | age_band | >70 | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | negative_subtype | normal_only | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 0 |
| A_multilead__dummy_majority__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 0 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | sex | male | 176 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | sex | female | 148 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | age_band | 51-60 | 47 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | age_band | <=50 | 22 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | age_band | 61-70 | 71 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | age_band | >70 | 184 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | sex | male | 177 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | sex | female | 157 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | age_band | 51-60 | 62 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | age_band | <=50 | 110 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | age_band | 61-70 | 73 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | age_band | >70 | 89 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | negative_subtype | normal_only | 177 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 148 |
| A_multilead__dummy_stratified__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 9 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | sex | male | 30 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | sex | female | 36 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | age_band | 51-60 | 13 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | age_band | <=50 | 7 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | age_band | 61-70 | 12 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | age_band | >70 | 34 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__logistic_regression__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | sex | male | 107 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | sex | female | 118 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | age_band | 51-60 | 42 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | age_band | <=50 | 25 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | age_band | 61-70 | 50 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | age_band | >70 | 108 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | negative_subtype | normal_only | 45 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 176 |
| A_multilead__logistic_regression__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 4 |
| A_multilead__mlp__v1 | A_multilead | false_negative | sex | male | 37 |
| A_multilead__mlp__v1 | A_multilead | false_negative | sex | female | 34 |
| A_multilead__mlp__v1 | A_multilead | false_negative | age_band | 51-60 | 10 |
| A_multilead__mlp__v1 | A_multilead | false_negative | age_band | <=50 | 5 |
| A_multilead__mlp__v1 | A_multilead | false_negative | age_band | 61-70 | 14 |
| A_multilead__mlp__v1 | A_multilead | false_negative | age_band | >70 | 42 |
| A_multilead__mlp__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__mlp__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__mlp__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__mlp__v1 | A_multilead | false_positive | sex | male | 118 |
| A_multilead__mlp__v1 | A_multilead | false_positive | sex | female | 126 |
| A_multilead__mlp__v1 | A_multilead | false_positive | age_band | 51-60 | 41 |
| A_multilead__mlp__v1 | A_multilead | false_positive | age_band | <=50 | 32 |
| A_multilead__mlp__v1 | A_multilead | false_positive | age_band | 61-70 | 57 |
| A_multilead__mlp__v1 | A_multilead | false_positive | age_band | >70 | 114 |
| A_multilead__mlp__v1 | A_multilead | false_positive | negative_subtype | normal_only | 81 |
| A_multilead__mlp__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 159 |
| A_multilead__mlp__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 4 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | sex | male | 27 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | sex | female | 34 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | age_band | 51-60 | 15 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | age_band | <=50 | 4 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | age_band | 61-70 | 14 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | age_band | >70 | 28 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__random_forest__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | sex | male | 76 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | sex | female | 92 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | age_band | 51-60 | 29 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | age_band | <=50 | 16 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | age_band | 61-70 | 38 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | age_band | >70 | 85 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | negative_subtype | normal_only | 32 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 134 |
| A_multilead__random_forest__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 2 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | sex | male | 26 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | sex | female | 36 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | age_band | 51-60 | 11 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | age_band | <=50 | 5 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | age_band | 61-70 | 13 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | age_band | >70 | 33 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | negative_subtype | normal_only | 0 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | negative_subtype | other_abnormal | 0 |
| A_multilead__xgboost__v1 | A_multilead | false_negative | negative_subtype | normal_with_other | 0 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | sex | male | 60 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | sex | female | 74 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | age_band | 51-60 | 25 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | age_band | <=50 | 12 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | age_band | 61-70 | 29 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | age_band | >70 | 68 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | negative_subtype | normal_only | 26 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | negative_subtype | other_abnormal | 107 |
| A_multilead__xgboost__v1 | A_multilead | false_positive | negative_subtype | normal_with_other | 1 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | sex | male | 226 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | sex | female | 188 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | age_band | 51-60 | 62 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | age_band | <=50 | 27 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | age_band | 61-70 | 87 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | age_band | >70 | 238 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | sex | male | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | sex | female | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | age_band | 51-60 | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | age_band | <=50 | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | age_band | 61-70 | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | age_band | >70 | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 0 |
| B_single_lead__dummy_majority__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 0 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | sex | male | 176 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | sex | female | 148 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | age_band | 51-60 | 47 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | age_band | <=50 | 22 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | age_band | 61-70 | 71 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | age_band | >70 | 184 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | sex | male | 177 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | sex | female | 157 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | age_band | 51-60 | 62 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | age_band | <=50 | 110 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | age_band | 61-70 | 73 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | age_band | >70 | 89 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 177 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 148 |
| B_single_lead__dummy_stratified__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 9 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | sex | male | 40 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | sex | female | 55 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | age_band | 51-60 | 25 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | age_band | <=50 | 7 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | age_band | 61-70 | 18 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | age_band | >70 | 45 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | sex | male | 257 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | sex | female | 266 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | age_band | 51-60 | 110 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | age_band | <=50 | 61 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | age_band | 61-70 | 141 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | age_band | >70 | 211 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 150 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 362 |
| B_single_lead__logistic_regression__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 11 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | sex | male | 28 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | sex | female | 46 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | age_band | 51-60 | 12 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | age_band | <=50 | 4 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | age_band | 61-70 | 17 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | age_band | >70 | 41 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__mlp__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | sex | male | 278 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | sex | female | 263 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | age_band | 51-60 | 111 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | age_band | <=50 | 79 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | age_band | 61-70 | 141 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | age_band | >70 | 210 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 186 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 345 |
| B_single_lead__mlp__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 10 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | sex | male | 29 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | sex | female | 49 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | age_band | 51-60 | 19 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | age_band | <=50 | 6 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | age_band | 61-70 | 17 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | age_band | >70 | 36 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__random_forest__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | sex | male | 286 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | sex | female | 243 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | age_band | 51-60 | 97 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | age_band | <=50 | 66 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | age_band | 61-70 | 146 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | age_band | >70 | 220 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 147 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 371 |
| B_single_lead__random_forest__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 11 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | sex | male | 37 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | sex | female | 45 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | age_band | 51-60 | 21 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | age_band | <=50 | 6 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | age_band | 61-70 | 15 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | age_band | >70 | 40 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | negative_subtype | normal_only | 0 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | negative_subtype | other_abnormal | 0 |
| B_single_lead__xgboost__v1 | B_single_lead | false_negative | negative_subtype | normal_with_other | 0 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | sex | male | 271 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | sex | female | 242 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | age_band | 51-60 | 101 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | age_band | <=50 | 59 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | age_band | 61-70 | 144 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | age_band | >70 | 209 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | negative_subtype | normal_only | 145 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | negative_subtype | other_abnormal | 354 |
| B_single_lead__xgboost__v1 | B_single_lead | false_positive | negative_subtype | normal_with_other | 14 |

## 12. Model artifacts

| Model | Artifact | SHA-256 (first 16) | Preferred |
|---|---|---|---|
| A_multilead__dummy_majority__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__dummy_majority__v1.joblib | 12e8dc0a6c927198 | False |
| A_multilead__dummy_stratified__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__dummy_stratified__v1.joblib | 28a8194bec48c24c | False |
| A_multilead__logistic_regression__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__logistic_regression__v1.joblib | 2602fdb911232b9f | False |
| A_multilead__mlp__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__mlp__v1.joblib | dda6b60cb51b11cd | False |
| A_multilead__random_forest__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__random_forest__v1.joblib | 7805a2e3eeb05ade | False |
| A_multilead__xgboost__v1 | results/experiments/phase4-fast-20261218/artifacts/A_multilead__xgboost__v1.joblib | 3d05b1c3a352b3ed | True |
| B_single_lead__dummy_majority__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__dummy_majority__v1.joblib | ca7ae583f359a71b | False |
| B_single_lead__dummy_stratified__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__dummy_stratified__v1.joblib | bcdab222a92f6faf | False |
| B_single_lead__logistic_regression__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__logistic_regression__v1.joblib | 95bc118a372e2470 | False |
| B_single_lead__mlp__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__mlp__v1.joblib | f405ff8e64fe5de0 | False |
| B_single_lead__random_forest__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__random_forest__v1.joblib | cb2206b04b5686b1 | True |
| B_single_lead__xgboost__v1 | results/experiments/phase4-fast-20261218/artifacts/B_single_lead__xgboost__v1.joblib | 215708ca4f70797d | False |

Generated model binaries are intentionally excluded from Git. Reproduction commands are documented in
`documentation/architecture/machine-learning-pipeline.md`.

## 13. Research figures

- [Clinical pathway model comparison](results/figures/phase4/fig01_clinical_model_comparison.png)
- [Wearable pathway model comparison](results/figures/phase4/fig02_wearable_model_comparison.png)
- [Clinical ROC curves](results/figures/phase4/fig03_A_roc.png)
- [Wearable ROC curves](results/figures/phase4/fig04_B_roc.png)
- [Clinical precision-recall curves](results/figures/phase4/fig05_A_pr.png)
- [Wearable precision-recall curves](results/figures/phase4/fig06_B_pr.png)
- [Confusion matrices for all eight configurations](results/figures/phase4/fig07_confusion_matrices.png)
- [Sensitivity versus specificity](results/figures/phase4/fig08_sensitivity_specificity.png)
- [Validation threshold curves](results/figures/phase4/fig09_validation_thresholds.png)
- [Training CV and validation performance](results/figures/phase4/fig10_training_validation.png)
- [Calibration reliability diagrams](results/figures/phase4/fig11_reliability.png)

## 14. Limitations

- MI labels are a research proxy; non-MI does not mean healthy.
- Retrospective PTB-XL recordings are cleaner than ambulatory wearable signals; Pathway B performance is not
  an estimate of real-world wearable diagnostic accuracy.
- National Hospital Kandy data, ethics approval, clinical validation and usability evidence remain pending.
- Calibration reflects this cohort and split; dataset shift in deployment is not quantified.
- Some subgroup cells are too small for reliable estimates and are explicitly marked as such.
- This is a bounded fast-profile search, not exhaustive optimisation; the extended profile is prepared for
  the post-demonstration week.

See `documentation/requirements/research-limitations.md` and `documentation/testing/phase4-testing-report.md`
for the complete audit trail.
