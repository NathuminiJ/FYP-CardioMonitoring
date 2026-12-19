# CardioMonitoring — demonstration reference sheet

Student: W.M. Nathumini Pramuditha Jayathilake (CB012526), BSc (Hons) Computer Science, University of Staffordshire / APIIT Sri Lanka.

Every number below comes from a committed evidence document or a local, gitignored research artefact. The source is named in each section. Nothing here is a clinical claim.

> **Research boundary.** The models classify retrospective PTB-XL ECG records as myocardial-infarction-associated (MI) or not. This is a **research proxy**. It does not predict post-discharge ACS deterioration, readmission or mortality. Scores are experimental classification scores, not probabilities of a future cardiac event. A below-threshold result is not evidence of safety.

## 1. Research problem

After discharge, ACS patients carry a high risk of recurrent events, but monitoring at home is intermittent. Wearables can produce continuous physiological data. However, black-box alerts are hard for clinicians to trust and generate false positives from motion and poor signal quality.

This project investigates whether an **explainable, context-aware** remote monitoring framework can be built end to end. The chain is: wearable multi-modal telemetry → ECG classification → SHAP/LIME explanation → contextual early-warning policy → clinician dashboard and patient app. Every stage is evaluated honestly and its limitations are stated.

## 2. Research objectives

| # | Objective | Status |
|---|---|---|
| O1 | Design a wearable multi-sensor prototype (ECG, HR/SpO2, temperature, motion, SD buffering, MQTT) | Firmware source complete. Compiles successfully with PlatformIO for `esp32dev` (RAM 15.4%, flash 64.9%; §12). **Not flashed or hardware-tested.** |
| O2 | Build a reproducible, leakage-safe ECG preprocessing and feature pipeline | Done. PTB-XL, 397 / 45 features, patient-level folds |
| O3 | Compare LR, RF, XGBoost and MLP on two pathways with rigorous evaluation | Done (8 configurations + dummy baselines, sealed held-out fold) |
| O4 | Provide genuine SHAP and LIME explanations with agreement, stability and latency analysis | Done (fast profile) |
| O5 | Implement a contextual early-warning engine (signal quality, missing data, persistence, deduplication, acknowledgement, resolution, audit) | Done (`cardiomon-contextual-research@1.0.0`) |
| O6 | Deliver a clinician dashboard (Cardio Track) and patient app (Heart Guard) on real backend data | Done. Flutter Web was verified; native iOS was not |
| O7 | Evaluate the integrated system (tests, latency, end-to-end workflow) | Done in software. No clinical or user study |

## 3. System architecture

```mermaid
flowchart LR
  W[ESP32 firmware<br/>source only] -. MQTT QoS0 .-> M
  S[Wearable simulator<br/>paho MQTT QoS1] -->|telemetry, status| M[(Mosquitto :1883)]
  M --> SUB[Ingestion subscriber<br/>validate, dedupe]
  SUB --> DB[(SQLite via SQLAlchemy)]
  API[Flask API :5001<br/>JWT, RBAC, patient isolation] --> DB
  API --> ML[Frozen models<br/>SHA-256 verified]
  API --> XAI[SHAP / LIME]
  API --> CTX[Contextual alert engine]
  CT[Cardio Track<br/>Laravel + Blade + Chart.js :8000] -->|server-side token| API
  HG[Heart Guard<br/>Flutter Web :3000] -->|in-memory JWT| API
```

- MQTT callbacks only validate and store. Inference runs on explicit API calls, either a stored-ECG replay or a precomputed-feature research pathway.
- PTB-XL replay sends calibrated mV records (100 Hz, 10 s, lead II for the wearable pathway) through the same frozen Phase 3 pipeline.
- Data origin is labelled everywhere as `simulated`, `ptbxl_replay` or physical. Physical data has not been collected.

## 4. Technology stack

| Layer | Technology |
|---|---|
| ML / research | Python 3.11, NumPy, pandas, SciPy, NeuroKit2, scikit-learn, imbalanced-learn, XGBoost, SHAP, LIME |
| Backend | Flask, SQLAlchemy, SQLite, JWT (access + refresh), paho-mqtt |
| Messaging | Eclipse Mosquitto (MQTT 3.1.1, port 1883) |
| Clinician dashboard | Laravel, PHP, Blade, Chart.js |
| Patient app | Flutter / Dart (Flutter Web demo) |
| Firmware | ESP32 Arduino via PlatformIO (`espressif32@6.8.1`), PubSubClient, ArduinoJson, sensor libraries |
| Testing | pytest + coverage, PHPUnit, flutter test / analyze, `scripts/run_tests.sh` (11 system checks) |

## 5. Dataset statistics (PTB-XL 1.0.3)

Source: `documentation/architecture/feature-engineering.md`, `results/metrics/phase4/experiment_manifest.json`.

| Item | Value |
|---|---|
| Source records | 21,799 (10 s, 12-lead, 100 Hz used) |
| Eligible records (primary MI-vs-rest cohort) | 19,920 |
| Patients (eligible) | 17,531 |
| MI / non-MI | 4,132 / 15,788 (≈20.7 % MI) |
| Train (folds 1–8) / validation (fold 9) / held-out test (fold 10) | 15,901 / 2,009 / 2,010 records |
| Patient overlap between partitions | 0 |
| Held-out test composition | 2,010 records, 414 MI |

## 6. ECG features

- Preprocessing: 0.5–40 Hz zero-phase filtering, per-lead signal quality assessment (flat, saturated or missing leads become NaN), and NeuroKit2 R-peak detection and delineation.
- Feature families: time-domain (14 per lead), spectral via Welch (10 per lead), rhythm/HRV, and morphology (Q, R, T amplitudes and durations, ST at J0 and J60, QRS and QT).

| Pathway | Leads | Features | Purpose |
|---|---|---|---|
| A — clinical multilead | 12 | **397** | Clinical reference pathway |
| B — single-lead wearable feasibility | Lead II proxy | **45** | Approximates what a single-lead wearable could provide |

Delineation was validated against PTB-XL+ 12SL. On fold 9, 83 % of Pathway A QRS durations were within 10 ms. QT is about 22 ms shorter than 12SL, which is a systematic bias, so these values must not be compared with clinical QT thresholds.

## 7. Patient-level splitting methodology

- The PTB-XL `strat_fold` assignment is patient-wise: all of a patient's records fall in a single fold.
  - Folds 1–8: training and grouped cross-validation (`GroupKFold` by `patient_id`).
  - Fold 9: validation, used for calibration, threshold selection and model selection.
  - Fold 10: **sealed held-out test**, read once after the experiment manifest was frozen and SHA-256 checksummed.
- Leakage prevention:
  - Imputation (median + missingness indicators), scaling and SMOTE are fitted inside training folds only.
  - SMOTE is used for LR only.
  - MLP early stopping is disabled, because its internal random split would mix patients.
  - Platt calibration is fitted on training out-of-fold predictions.
- Threshold rule, applied on fold 9 only: maximise specificity subject to recall ≥ 0.85, specificity ≥ 0.10 and predicted-positive rate ≤ 0.90.
- Selection rule, fixed before fold 10: maximise validation ROC-AUC among models meeting the threshold constraints. Tie-breaks are specificity, AP, F1, speed and interpretability (LR > RF > XGB > MLP).

## 8. Models: 4 families × 2 pathways = 8 configurations

Logistic Regression, Random Forest, XGBoost and MLP, each trained on Pathway A and Pathway B. Majority and stratified dummy baselines were included as sanity checks (ROC-AUC 0.5 and 0.5041). The fast execution profile was used: 3 search iterations, 3 grouped-CV splits and 200 patient-clustered bootstrap repetitions.

### Held-out test results (fold 10, n = 2,010, 414 MI)

Source: `results/metrics/phase4/heldout_test_results.csv`, `documentation/evidence/phase4-research-results.md`.

| Model | Accuracy | Precision | Recall | Specificity | F1 | ROC-AUC | PR-AUC | Threshold |
|---|---|---|---|---|---|---|---|---|
| A LR | 0.8552 | 0.6073 | 0.8406 | 0.8590 | 0.7052 | 0.9246 | 0.7884 | 0.1968 |
| A MLP | 0.8433 | 0.5843 | 0.8285 | 0.8471 | 0.6853 | 0.9060 | 0.7916 | 0.1480 |
| A RF | 0.8861 | 0.6775 | 0.8527 | 0.8947 | 0.7551 | 0.9529 | 0.8622 | 0.2676 |
| **A XGBoost (selected clinical)** | **0.9025** | **0.7243** | **0.8502** | **0.9160** | **0.7822** | **0.9588** | **0.8741** | 0.2614 |
| B LR | 0.6925 | 0.3789 | 0.7705 | 0.6723 | 0.5080 | 0.8109 | 0.5430 | 0.1656 |
| B MLP | 0.6940 | 0.3859 | 0.8213 | 0.6610 | 0.5251 | 0.8176 | 0.5779 | 0.1685 |
| **B RF (selected wearable)** | **0.6980** | **0.3884** | **0.8116** | **0.6685** | **0.5254** | **0.8260** | **0.5996** | **0.15085** |
| B XGBoost | 0.7040 | 0.3929 | 0.8019 | 0.6786 | 0.5274 | 0.8314 | 0.6184 | 0.1495 |

Confusion matrices:

| Model | TP | TN | FP | FN |
|---|---|---|---|---|
| A XGBoost | 352 | 1,462 | 134 | 62 |
| B RF | 336 | 1,067 | 529 | 78 |

95 % patient-clustered bootstrap CIs for ROC-AUC:

| Model | ROC-AUC 95 % CI |
|---|---|
| A XGBoost | 0.9494–0.9675 |
| B RF | 0.7991–0.8501 |

### Model selection, frozen before test

| Role | Model | Validation (fold 9) | Grouped CV (folds 1–8) ROC-AUC |
|---|---|---|---|
| Clinical | `A_multilead__xgboost__v1` | ROC-AUC 0.9590, recall 0.8519, specificity 0.9098 | 0.9651 |
| Wearable | `B_single_lead__random_forest__v1` | ROC-AUC 0.8601, recall 0.8519, specificity 0.6562 | 0.8387 |

- B XGBoost had a slightly higher test ROC-AUC (0.8314). It was **not** chosen, because it scored lower on validation (0.8558) and selection was frozen before the test fold was read.
- Targets on test:
  - 2 of 8 configurations met recall ≥ 0.85.
  - 4 of 8 met the ROC-AUC target.
  - **No wearable configuration reached ROC-AUC ≥ 0.85.**
- The deployed wearable threshold is **0.15085023184503468**, frozen and unchanged.

## 9. Explainable AI methodology (Phase 5)

Source: `documentation/evidence/phase5-research-results.md`, `results/metrics/phase5/`.

**SHAP**
- `shap.TreeExplainer` with interventional perturbation and probability output.
- Training-only background (100 rows); 150 validation rows evaluated.
- Additivity max error: 1.56e-07 (clinical) and 2.52e-05 (wearable).
- Repeated identical input gives a max difference of 0.0, so it is deterministic.

**LIME**
- `LimeTabularExplainer` with discretised continuous features, 500 perturbations, 10 features, seed 42, and 6 cases per model.
- Local fidelity (mean absolute surrogate error): 0.681 clinical (poor) and 0.322 wearable (moderate).
- LIME is shown as **secondary, directional** evidence only.

**Agreement and stability**

| Measure | Clinical | Wearable |
|---|---|---|
| SHAP-vs-LIME top-5 Jaccard (agreement) | 0.019 | 0.433 |
| LIME top-5 Jaccard across 3 seeds (stability) | 0.204 | 1.000 |

The two methods use different mechanisms, and agreement does not prove clinical correctness.

**Top global SHAP features**

| Pathway | Top features |
|---|---|
| Clinical | V3 R amplitude, V2 Q duration, aVR T amplitude |
| Wearable | Lead II Q duration, ST at J0, Q amplitude |

**Output-space distinction**

The deployed score is the Platt-**calibrated** probability. SHAP explains the **uncalibrated** model output. For the demo record ECG 17:

| Quantity | Value |
|---|---|
| SHAP base value | 0.3377 |
| Uncalibrated output (SHAP base + contributions) | 0.4332 |
| Calibrated score shown and compared with the threshold | 0.2747 |

Both apps label these output spaces explicitly.

## 10. Contextual alert policy (`cardiomon-contextual-research@1.0.0`)

- **Signal quality gate.** A poor or insufficient ECG raises `ECG_SIGNAL_INSUFFICIENT` and **no inference is run**.
- **ECG classification.** A calibrated score ≥ frozen threshold raises `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` (HIGH) with a linked prediction and SHAP explanation.
- **Symptoms.** Patient-reported symptoms needing review raise `SYMPTOM_REQUIRES_REVIEW` (MEDIUM).
- **Missing physiology and connectivity.**
  - Missing readings raise `PHYSIOLOGICAL_DATA_MISSING` or `SENSOR_DISCONNECTED`, which are kept as separate findings.
  - A lost heartbeat raises `DEVICE_CONNECTIVITY_INTERRUPTION`.
  - Missing values are stored as null and shown as "Unavailable". They are never imputed for display.
- **Deduplication and persistence.**
  - An active alert matching the same patient, category and reason code is updated within the cooldown (its repeat count increments) instead of creating a duplicate.
  - Telemetry is idempotent on `(device_id, boot_id, stream, seq)`.
- **Lifecycle.** Created → acknowledged → resolved manually, with clinician notes. Every transition is recorded in the alert history and audit log.
- **Limits.** There is no combined clinical risk probability, no diagnosis, no triage and no automatic "recovery" claim.

## 11. Measured processing latency

**Model-only inference benchmark** (Apple M2, 16 GB; `results/metrics/phase4/inference_benchmark.json`)

| Model | Single-record median | p95 | Model load |
|---|---|---|---|
| A XGBoost (clinical) | 7.544 ms | 7.635 ms | 7.4 ms |
| B RF (wearable) | 8.131 ms | 8.271 ms | 70 ms |

**Explanation latency** (Phase 5, explanation only)

| Model | SHAP mean | LIME mean |
|---|---|---|
| Clinical | 9.61 ms | 81.86 ms |
| Wearable | 94.69 ms | 30.41 ms |

**Integrated demo path** (`results/metrics/phase7_phase8/demo_latency.json`, **single observation n = 1**, ECG 17, excludes the 10 s acquisition window)

| Stage | Time |
|---|---|
| Preprocessing | 17.57 ms |
| Feature extraction | 13.57 ms |
| Model inference | 21.86 ms |
| ECG inference API round trip | 267.53 ms |
| SHAP API round trip | 132.13 ms |
| Contextual decision | 0.02 ms |
| Contextual persistence | 1.61 ms |
| Contextual review API | 6.62 ms |
| Alert API | 1.61 ms |

This is an indicative single run, not a benchmark distribution.

## 12. Automated testing and verification

| Check | Result |
|---|---|
| `scripts/run_tests.sh` system checks | 11 / 11 passed (Phase 12; re-run in Phase 13, see `PROJECT_STATUS.md`) |
| pytest (backend + ML) | 298 passed, 60 % branch coverage |
| PHPUnit (Cardio Track) | 14 passed (13 in Phase 12, plus the LIME display regression test in Phase 13) |
| Flutter tests / analyze (Heart Guard) | 24 passed / no issues |
| MQTT loopback | 10 / 10 |
| Flutter Web release build | Passed |
| End-to-end demo workflow | ECG 3 → 0.1391 (below threshold); ECG 17 → 0.2747 (above threshold, automatic HIGH alert, SHAP); acknowledge → resolve; poor signal; disconnection; patient isolation (HTTP 403/404) |
| Firmware compile | PlatformIO `pio run -e esp32dev`: SUCCESS (exit 0) after fixing a header collision and ArduinoJson v7 / PubSubClient API errors. Compile only: not flashed. See `wearable/firmware/BUILD_STATUS.md` |
| Screenshots | `documentation/evidence/phase13/screenshots/` (Playwright, live services) |

## 13. Research limitations

- PTB-XL MI classification is a proxy. The work makes no claim about predicting post-discharge ACS deterioration and has no prospective or clinical validation.
- No NHK or other clinical partner data was available or used.
- The wearable pathway is a lead II **proxy** from 12-lead clinical recordings. Real AD8232 chest-strap ECG has a different domain (electrodes, noise, motion, ADC scaling), and raw ADC ECG is not a valid model input.
- The wearable model shows **moderate** performance: specificity 0.6685 means many false positives at the recall-oriented threshold, and ROC-AUC is below the 0.85 target.
- Fast experiment profile: limited hyperparameter search (3 iterations) and 200 bootstrap repetitions.
- LIME fidelity is poor on the clinical model. Explanation agreement is low there.
- Latency for the integrated path is a single observation.
- Firmware has not been flashed or bench-tested. Sensors, SD buffering, battery and garment are unverified. No human-connected ECG testing was performed, because it would need isolation review and ethics approval.
- Heart Guard keeps tokens in memory only, so a browser refresh logs the patient out. This is a deliberate security trade-off (see the viva notes).
- SQLite and a single-node development deployment: no production hardening, TLS or MQTT authentication in the demo configuration.

## 14. Remaining development work

1. Bench-test the firmware on the physical ESP32 and sensors (safety-reviewed), then record real AD8232 data for a domain-shift study.
2. Run the extended experiment profile: broader search and more bootstrap repetitions.
3. Add secure session persistence for Heart Guard (httpOnly SameSite refresh cookie + CSRF).
4. Production hardening: PostgreSQL, TLS, MQTT ACLs and credentials, migrations and an async explanation queue.
5. Native iOS build and test of Heart Guard.
6. Usability evaluation with clinicians and patients, subject to ethics approval.
