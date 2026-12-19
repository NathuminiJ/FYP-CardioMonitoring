# Viva and supervisor preparation — questions and answers

These answers describe what is actually implemented in this repository and what was actually measured. Numbers match [DEMO_REFERENCE.md](DEMO_REFERENCE.md).

---

### 1. Why was this research problem selected?

Patients discharged after an acute coronary syndrome face a high-risk period when they are monitored only intermittently. Wearables can stream ECG and vital signs, but clinicians are reluctant to trust opaque alerts. Motion and poor electrode contact also cause false alarms.

The project addresses three gaps together:
- **Explainability**: SHAP and LIME on every classification.
- **Context**: signal quality, missing data, connectivity and symptoms.
- **Integration**: device → MQTT → backend → clinician and patient apps.

The aim is a reproducible research framework, not a medical device.

### 2. Why was PTB-XL used?

- PTB-XL 1.0.3 is the largest open, de-identified, expert-annotated 12-lead ECG dataset: 21,799 records from about 18.8k patients.
- It is freely licensed, so results are reproducible without ethics approval for data access.
- It provides SCP-ECG diagnostic statements, from which an MI label can be derived. It also provides **patient-wise recommended folds** (`strat_fold`), which make leakage-safe evaluation straightforward.
- PTB-XL+ adds reference 12SL measurements. I used these to validate my own delineation: 83 % of QRS durations were within 10 ms.
- No post-discharge ACS wearable dataset with outcomes was available to me. NHK data was not obtained.

### 3. Why is MI classification a research proxy?

The clinical question is whether a patient will deteriorate after discharge. That requires longitudinal outcome data, which I do not have.

What I *can* evaluate rigorously is whether an ECG shows **MI-associated patterns**, a measurable, labelled ECG phenomenon that is clinically related to ACS. The models therefore answer "does this 10-second ECG resemble PTB-XL records labelled MI?" They do not answer "will this patient have a heart attack?"

The scores are experimental classification scores, not risk probabilities. Every UI screen and alert text states this.

### 4. Why does patient-level splitting matter?

Some PTB-XL patients have several recordings. If the same patient appeared in both training and test, the model could memorise patient-specific morphology (electrode placement, body habitus) and the test score would be optimistically biased. That is data leakage.

What I did:
- Used the patient-wise `strat_fold`: folds 1–8 for training, fold 9 for validation and fold 10 as a sealed test set. There was **0 patient overlap**.
- Used `GroupKFold` by `patient_id` for cross-validation.
- Fitted imputation, scaling and SMOTE inside training folds only.
- **Disabled** MLP early stopping, because its internal random validation split would mix records from the same patient.
- Computed bootstrap confidence intervals with patient-clustered resampling.

### 5. Why compare four machine learning models?

They span the main inductive biases for tabular data:

| Model | Inductive bias |
|---|---|
| Logistic Regression | Linear, interpretable baseline |
| Random Forest | Bagged trees, robust to noise and missing indicators |
| XGBoost | Boosted trees, often strongest on tabular data |
| MLP | Non-linear neural network |

Comparing them on the same folds, features and threshold rule shows whether complexity is justified. Dummy baselines (ROC-AUC 0.5 and 0.5041) confirm that the models learn real signal.

I ran each family on two pathways (A: 12-lead, 397 features; B: single-lead, 45 features), giving 8 configurations. Paired patient-clustered bootstrap comparisons check whether differences are real: 18 of 30 comparisons had CIs excluding zero, so small differences are not claimed as superiority.

### 6. Why was XGBoost selected for the clinical pathway?

Selection was pre-registered and frozen **before** the test fold was read: maximise **validation** ROC-AUC among models that meet recall ≥ 0.85 at their validation threshold.

| Measure | A XGBoost |
|---|---|
| Validation ROC-AUC | 0.9590 (highest) |
| Validation recall / specificity | 0.8519 / 0.9098 |
| Grouped CV ROC-AUC | 0.9651 |
| Held-out ROC-AUC (95 % CI) | 0.9588 (0.9494–0.9675) |
| Held-out recall / specificity | 0.8502 / 0.9160 |
| Held-out F1 | 0.7822, best of all 8 |

It also has fast TreeSHAP: 9.6 ms per explanation.

### 7. Why was Random Forest selected for the wearable pathway?

Under the same frozen rule, B RF had the best validation ROC-AUC among eligible models:

| B RF measure | Value |
|---|---|
| Validation ROC-AUC (B XGBoost: 0.8558) | 0.8601 |
| Validation recall | 0.8519 |
| Validation specificity | 0.6562 |
| Held-out ROC-AUC | 0.8260 |
| Held-out recall / specificity | 0.8116 / 0.6685 |

B XGBoost scored slightly higher on test (0.8314). **I did not switch models after seeing test results**, because that would invalidate the held-out estimate. The paired CI shows the difference is small. The frozen wearable threshold is 0.15085023184503468.

### 8. Why did the wearable model perform worse?

- **Less information.** A single lead II proxy cannot see the anterior and lateral leads (V2–V6) where many MI patterns appear. The clinical model's top SHAP features are V3 R amplitude and V2 Q duration, which a single lead cannot provide.
- **45 versus 397 features.** Morphology is reduced to one lead's Q, R, T and ST measurements.
- The 100 Hz sampling rate and 0.5–40 Hz filtering limit fine QRS detail, such as small Q waves.

As a result, the wearable model reaches ROC-AUC 0.826 against 0.959. At a recall-oriented threshold, specificity is 0.6685, with 529 false positives out of 1,596 non-MI test records. This is why the contextual layer, clinician review and explanations matter, and why the wearable pathway is presented as a **feasibility study** that did not meet the ROC-AUC ≥ 0.85 target.

### 9. Why were SHAP and LIME used?

- **SHAP (TreeSHAP)** gives exact, additive, deterministic attributions for tree models.
  - Base value + contributions reconstruct the model output, with a maximum error of 1.56e-07 (clinical) and 2.52e-05 (wearable).
  - It supports global importance and local explanations.
- **LIME** is model-agnostic and gives an independent local linear view. Comparing the two tests whether explanations are robust.
- Findings were reported honestly:

| Measure | Clinical | Wearable |
|---|---|---|
| LIME fidelity (mean absolute surrogate error) | 0.681 (poor) | 0.322 (moderate) |
| SHAP–LIME top-5 Jaccard | 0.019 | 0.433 |

  LIME is therefore shown as secondary, directional evidence with its fidelity, and SHAP is primary.
- Stability: repeated SHAP runs are identical. LIME top-5 Jaccard across seeds is 0.204 (clinical) and 1.0 (wearable).

### 10. How do calibrated scores differ from SHAP attribution space?

The deployed score is a **Platt-calibrated** probability, fitted on training out-of-fold predictions so that it is better aligned with observed frequencies. The threshold is applied to this calibrated score.

TreeSHAP explains the **uncalibrated** tree-ensemble output. For ECG 17:

| Quantity | Value |
|---|---|
| SHAP base value | 0.3377 |
| Uncalibrated output (base + contributions) | 0.4332 |
| Calibrated score | 0.2747 |
| Threshold | 0.15085 |

Because calibration is a monotonic transform, contribution *directions* and *ranking* remain meaningful, but SHAP values do not add up to the calibrated score. Both apps label "SHAP explains the uncalibrated model output" explicitly, to avoid misinterpretation.

### 11. How does the contextual monitoring engine work?

`cardiomon-contextual-research@1.0.0` (`config/contextual_policy.json`, `backend/services/contextual/`) is a transparent, versioned, rule-based layer on top of the frozen model. It does not change the model.

It evaluates:
- **ECG quality first.** Poor quality raises `ECG_SIGNAL_INSUFFICIENT` and skips inference.
- **Calibrated score versus frozen threshold.** At or above the threshold raises `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` (high priority), with the prediction and SHAP explanation linked.
- **Missing physiology and sensor disconnection**, as separate findings.
- **Stale data**: older than 120 s.
- **Device connectivity**: last will or lost heartbeat.
- **Battery**: low at ≤ 20 %, critical at ≤ 10 %.
- **Patient symptoms requiring review**: chest pain, shortness of breath, dizziness, palpitations, fatigue.

Each finding has a category, priority, reason code, plain-language explanation and research label. The engine never produces a combined risk probability or a diagnosis.

### 12. How are duplicate alerts prevented?

1. **Message level.** Telemetry is idempotent on the unique key `(device_id, boot_id, stream, seq)`, so MQTT redeliveries and SD/backfill replays are stored once.
2. **Alert level.** Before creating an alert, the service looks for the most recent unresolved alert for the same patient, category and reason code within that category's cooldown. The cooldown is 300 s for ECG classification, 180 s for poor signal and 600 s for symptoms.
   - If such an alert exists, it updates the existing alert and increments its repeat count.
   - After 3 repeats it can escalate.
   - Outside the cooldown, or after resolution, a new independent alert is created.
3. **Inference caching.** SHAP results are cached by input hash, so repeated explanation requests do not create new artefacts.

### 13. How is poor signal quality handled?

- The ECG pipeline runs per-lead signal quality assessment. Missing, flat, saturated or negligible-amplitude leads are hard failures and give NaN features. Quality is graded good, acceptable, poor or unusable.
- The contextual policy accepts only `good` or `acceptable` for interpretation. Poor or unusable quality raises `ECG_SIGNAL_INSUFFICIENT` (medium priority), and **the model is not run**, so no misleading score is produced.
- Telemetry carries a signal-quality field, which both apps display. The demo command `./scripts/demo_control.sh poor-signal` shows this behaviour.

### 14. How does MQTT communication work?

| Item | Detail |
|---|---|
| Broker | Local Mosquitto on port 1883 |
| Topics | `cardiomon/v1/devices/{device_id}/{stream}` |
| Device ID format | `^cm-(esp32\|sim)-[0-9a-f]{6}$`, so the source type is visible |
| Personal data in topics | None |
| Simulator | paho-mqtt at QoS 1, with a retained status topic and a last-will message (`reason = last_will`) for unexpected disconnects |
| Firmware | PubSubClient at QoS 0, with last will |

Ingestion:
- A dedicated backend subscriber validates each envelope against the C4 contract and resolves the registered device and its assigned patient. Unregistered or unassigned devices are rejected.
- It stores with deduplication via a bounded queue and reconnects automatically.
- MQTT callbacks never run inference.
- The apps never connect to the broker. They read through the authenticated REST API.

### 15. How does offline buffering work?

**Firmware (`sd_buffer.cpp`, source only, not hardware-tested)**
- When Wi-Fi or MQTT is down, envelopes are appended as JSON lines to files on the SD card.
- After reconnection, live publishing resumes first. `replayBatch` then publishes buffered lines in rate-limited batches.
- Lines that fail to publish, and malformed lines, are written back to the file rather than discarded. A file is removed only when every line has been published.

**Simulator (`wearable/simulator/buffer.py`)**
- A bounded (5,000 message) persistent buffer is cleared only for messages that were **acknowledged**.
- The code notes that a QoS 1 PUBACK is not the same as database persistence. The backend's dedupe key makes replays safe.

Backfill messages carry `delivery_mode = "backfill"`. The demo showed 3 backfilled rows correctly deduplicated.

### 16. How do authentication and patient isolation work?

**Flask JWT authentication**
- Passwords are hashed with PBKDF2-SHA256 and a 16-byte salt (Werkzeug).
- Access tokens are short-lived, and refresh tokens are issued alongside them.
- Logout revokes tokens through a revocation list.

**Role-based access**
- Roles are clinician, admin and patient.
- Every patient-data query goes through `authorized_patient_ids_query`. A patient can only reach their own record, and other IDs return 403/404, as verified in tests and the integration run.

**Cardio Track (Laravel)**
- Tokens are kept **server-side in the encrypted Laravel session**. The browser only receives the session cookie.
- Routes are protected by middleware, with CSRF on forms.

**Heart Guard (Flutter Web)**
- Tokens are kept **in memory only**, never in `localStorage`, where an XSS attack could read them. The trade-off is that a page refresh requires logging in again.
- A safe persistent session would need an httpOnly SameSite refresh cookie plus CSRF protection. That was deferred as a security-sensitive change.

### 17. How was system performance evaluated?

**Model level**
- Accuracy, precision, recall, specificity, F1, ROC-AUC, PR-AUC and confusion matrices on the sealed held-out fold.
- Patient-clustered bootstrap 95 % CIs and paired comparisons.
- Subgroup analysis by sex, age band and signal quality.
- Calibration metrics.

**Latency**
- Model-only benchmark: clinical 7.5 ms and wearable 8.1 ms median per record on an Apple M2.
- Explanation latency: SHAP 9.6 / 94.7 ms; LIME 81.9 / 30.4 ms.
- One integrated end-to-end observation: ECG inference API 267.5 ms and SHAP API 132.1 ms. This was n = 1, so it is reported as indicative only.

**Software**
- 298 pytest tests with 60 % coverage, 14 PHPUnit tests and 24 Flutter tests.
- 11 system checks, including health, database, frozen manifest SHA-256 and the services.
- MQTT loopback 10 / 10.
- A full end-to-end demo workflow and Playwright screenshots of both live applications.

### 18. Which research objectives have been achieved?

- A reproducible, leakage-safe ECG pipeline and comparative evaluation of four model families on two pathways, with a sealed test set.
- Genuine SHAP and LIME with agreement, stability, fidelity and latency analysis.
- A transparent contextual early-warning engine with deduplication, acknowledgement, resolution and audit.
- A Flask backend with MQTT ingestion, JWT/RBAC and patient isolation.
- A working Cardio Track clinician dashboard and Heart Guard patient app on real backend data, including real PTB-XL ECG replay, live classification, SHAP charts and alert lifecycle.
- Firmware source for all sensors, compiled successfully with PlatformIO for `esp32dev` (compile only, not flashed; `wearable/firmware/BUILD_STATUS.md`).

### 19. Which research targets have not been achieved?

- **Wearable ROC-AUC ≥ 0.85**: not met (0.826 held-out).
- **Recall ≥ 0.85 on test**: met by only 2 of 8 configurations. The selected wearable model reached 0.8116 on test, even though its threshold met 0.85 on validation.
- **Physical wearable validation**: the firmware has not been flashed or bench-tested.
- **Clinical validation, clinician usability study and NHK data**: none.
- **Prediction of post-discharge deterioration**: out of reach with the available data; MI classification is a proxy.

### 20. What remains incomplete?

- Hardware bench testing (ESP32 + AD8232, MAX30102, DS18B20, MPU6050, SD card, battery) and an AD8232-to-model domain-shift study.
- Extended experiment profile (larger hyperparameter search, more bootstrap repetitions).
- Persistent secure session in Heart Guard; native iOS build.
- Production hardening: TLS, MQTT authentication and ACLs, PostgreSQL and migrations, async explanation jobs.
- Usability evaluation with clinicians and patients, after ethics approval.

### 21. What is the original research contribution?

An **end-to-end, honestly evaluated, explainable and context-aware remote cardiac monitoring framework** that connects:

1. A leakage-safe, patient-level comparison of four model families on **matched 12-lead versus single-lead pathways**. This quantifies how much discriminative performance is lost moving towards a wearable form factor: ROC-AUC 0.959 → 0.826 under identical protocols.
2. Deployment-time **dual explanations** (SHAP primary, LIME secondary), with measured agreement, stability, fidelity and latency. The calibrated-score versus SHAP-space distinction is surfaced explicitly in the UI.
3. A **versioned contextual alert policy** that gates inference on signal quality, separates missing-data and connectivity findings, and deduplicates alerts with a full acknowledgement and resolution audit trail.
4. **Provenance-aware integration**: simulated, PTB-XL replay and physical data are labelled end to end, from MQTT topics to the dashboards, together with frozen, checksummed model artefacts.

The contribution is the integrated, transparent and reproducible framework and its evaluation, not a clinically validated predictor.
