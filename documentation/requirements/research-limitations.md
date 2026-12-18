# Research Limitations

| Item | Value |
|---|---|
| Document status | v1.0, end of Phase 1 (18 December 2026). Reviewed at the end of every phase. |
| Purpose | Records what this project can and cannot claim, why, and how each limitation is mitigated. |
| Related | [System architecture](../architecture/system-architecture.md) · [Data flow R2–R3](../architecture/data-flow.md) · [TDR-011 to TDR-014](../architecture/technical-decision-records.md) · [Security, privacy and ethics](../architecture/security-privacy-ethics.md) · [Reproducibility](../architecture/reproducibility.md) · [RTM](requirements-traceability-matrix.md) |

Each limitation lists its **impact** on the conclusions, the **mitigation** (marked IMPLEMENTED or PLANNED) and the **residual** limitation that remains after mitigation. The dataset figures below were measured from the downloaded PTB-XL 1.0.3 metadata on 18 December 2026. They are descriptive facts about the dataset, not experimental results.

## 1. Claims boundary

| The project can claim (once evidence exists) | The project must not claim |
|---|---|
| Classification performance of the four model families on the PTB-XL 1.0.3 test fold, for the declared label definition, with confidence intervals | That the system predicts future post-discharge deterioration, readmission or death after ACS |
| That a single-lead model trained on PTB-XL runs end-to-end on wearable-format input (feasibility) | That single-lead performance on PTB-XL carries over to the wearable device |
| How faithful, stable and mutually consistent the SHAP and LIME explanations are for the trained models | That explanations identify physiological causes |
| Measured latencies, reliability and false-alert behaviour of the software in bench, simulated and replay scenarios | Clinical accuracy of the SpO₂, temperature, heart-rate or activity measurements |
| That the integrated platform implements the specified functions | Clinical safety, clinical effectiveness or regulatory compliance as a medical device |

The ML output is named an **experimental classification score** everywhere (TDR-013).

## 2. Clinical task and labels

### L-01 The model task is not the clinical goal
* **Limitation.** The project's motivation is early warning for post-discharge ACS patients. The available labelled data (PTB-XL) supports **classifying ECG patterns** in individual 10 s recordings, for example MI vs. normal. It contains no follow-up outcomes, so it cannot train or validate a model of future deterioration.
* **Impact.** Any reported metric describes pattern classification on retrospective ECGs only.
* **Mitigation.** IMPLEMENTED: terminology and contract disclaimers (TDR-013; contracts C7–C10). PLANNED: the final report states this boundary in the abstract, results and conclusion.
* **Residual.** Clinical usefulness for early warning remains a hypothesis for future prospective work.

### L-02 Retrospective, historic, single-source data
* **Limitation.** In PTB-XL 1.0.3 the `recording_date` field spans **9 November 1984 to 11 June 2001**. The records were acquired on **11** device types and the `site` field takes **51** distinct values. The recorded population, acquisition hardware and clinical practice differ from post-discharge ACS patients in Sri Lanka wearing a single-lead device in 2026.
* **Impact.** External validity is limited. Class prevalence in PTB-XL differs from the target population, so predictive values and PR-AUC do not transfer.
* **Mitigation.** PLANNED: report the dataset characteristics with results. Interpret PR-AUC relative to the test-fold prevalence.
* **Residual.** No local validation (see L-16).

### L-03 Label quality varies across folds
* **Limitation.** `validated_by_human` is true for **73.65 %** of records overall, **64.15–68.12 %** in folds 1–8, and **100 %** in folds 9 and 10. Training labels therefore include reports that were not validated by a human.
* **Impact.** Label noise in training data can lower performance and distort feature attributions.
* **Mitigation.** PLANNED: validation and testing use only folds 9 and 10 (human-validated), as recommended by the PTB-XL authors. The SCP likelihood threshold used to define labels is fixed and documented before training (data flow R2).
* **Residual.** Training-label noise cannot be removed. It is reported, not corrected.

### L-04 Label definition and class imbalance shape the result
* **Limitation.** Choices such as MI vs. NORM, how multi-label records are handled and which likelihood threshold is used all change the population and the class balance.
* **Impact.** Results are valid only for the declared label definition.
* **Mitigation.** PLANNED: the label definition is fixed before training and stored in every model record (`model.label_definition`, contract C7). Imbalance handling runs only inside training partitions (R2 control 2).
* **Residual.** Results are not comparable with studies that use different label definitions unless re-run.

### L-05 De-identification artefacts in metadata
* **Limitation.** Ages above 89 are coded as **300** in PTB-XL (293 records, 262 patients). The maximum of all other ages is 89.
* **Impact.** Treating age as a plain number would introduce an extreme outlier.
* **Mitigation.** PLANNED (Phase 2): if age is used as a feature, the value 300 is treated as "≥ 90" or capped, with a unit test.
* **Residual.** None expected once handled.

### L-06 Two published record counts
* **Limitation.** The PTB-XL 1.0.3 landing page abstract states 21,799 records, while its page meta description states 21,801.
* **Impact.** None on results. The local copy was verified against the published `SHA256SUMS.txt` and contains **21,799** records with 21,799 unique `ecg_id` values.
* **Mitigation.** IMPLEMENTED: both published figures are recorded in `ml_engine/data/ptbxl.py` and the provenance file. The verification report records the measured count.

## 3. Signal domain

### L-07 Clinical 12-lead ECG vs. wearable single-lead ECG
* **Limitation.** PTB-XL contains resting 12-lead ECGs from clinical electrocardiographs. The wearable records one lead through an AD8232 front end, with different electrode placement and noise sources. Some MI patterns appear only in particular leads.
* **Impact.** Single-lead models lose information, and performance on PTB-XL does not imply performance on the device (domain shift).
* **Mitigation.** PLANNED: the single-lead pathway in TDR-012 and data flow R3. Steps:
  * select a PTB-XL lead that resembles the wearable placement, using the validation fold;
  * report a 12-lead reference model to quantify the information lost;
  * apply harmonised preprocessing to both sources;
  * compare feature distributions across PTB-XL, simulator and bench data.
* **Residual.** Wearable inference is reported as a **feasibility demonstration** without accuracy claims.

### L-08 100 Hz sampling
* **Limitation.** Only the 100 Hz version (`records100`) was downloaded. It cannot represent high-frequency QRS detail available at 500 Hz.
* **Impact.** Features that depend on fine morphology are unavailable or less precise.
* **Mitigation.** The wearable pathway resamples to 100 Hz anyway (TDR-011). The 500 Hz data (estimated 2.6 GB) can be added later if Phase 2 analysis justifies it, without changing the acquisition tool.
* **Residual.** Conclusions apply to 100 Hz signals.

### L-09 Clinical recordings are cleaner than ambulatory recordings
* **Limitation.** **5,010** PTB-XL records carry at least one of the `baseline_drift`, `static_noise`, `burst_noise` or `electrodes_problems` annotations. These are resting recordings, and they do not represent the motion artefacts of a garment-mounted sensor during daily activity.
* **Impact.** Models trained on PTB-XL may not be robust to wearable noise.
* **Mitigation.** PLANNED: signal-quality gating before inference (contract C5; data flow F3), with predictions rejected as `rejected_low_quality`.
* **Residual.** Real ambulatory robustness is not measured (see L-14).

## 4. Wearable sensors and hardware

### L-10 AD8232 ECG front end
* **Limitation.** The AD8232 module is a hobbyist or evaluation board. Its overall gain depends on the board variant and is uncalibrated, so samples are **arbitrary units** until a bench calibration exists (contracts §1.3).
* **Mitigation.** PLANNED: amplitude-normalised or interval-based features. Bench calibration with a signal source. Lead-off detection reported as a quality flag.
* **Residual.** Not a medical-grade ECG.

### L-11 MAX30102 SpO₂ and pulse rate
* **Limitation.** The MAX30102 has not been clinically validated for SpO₂ in this configuration. Reflectance pulse oximetry is affected by motion, perfusion, contact pressure, ambient light and skin pigmentation. Pulse oximeters have been shown to overestimate oxygen saturation in some patient groups (Sjoding et al., "Racial Bias in Pulse Oximetry Measurement", *N Engl J Med* 2020;383(25):2477–2478, https://doi.org/10.1056/NEJMc2029240).
* **Mitigation.** PLANNED: SpO₂ is shown with its quality class and `method` and labelled as indicative. A `spo2_low_persistent` alert requires persistence and a minimum signal-quality class (contracts C5, C10). Pulse rate (PPG) is kept separate from heart rate (ECG) (contract C4).
* **Residual.** Values cannot be interpreted clinically.

### L-12 DS18B20 skin temperature
* **Limitation.** The sensor measures skin surface temperature, which is affected by ambient temperature, clothing and contact. It is **not** core body temperature (contract C4).
* **Mitigation.** PLANNED: labelled "skin temperature" and shown as a trend. Contract C10 defines no temperature-based alert.

### L-13 MPU6050 activity and posture
* **Limitation.** Activity classes (`rest`, `light`, `moderate`, `vigorous`) come from a heuristic movement index that has not been validated against a reference device. Posture estimation from one garment position is approximate.
* **Mitigation.** PLANNED: activity is used only as **context** for alert rules and quality gating, with the method versioned (`mpu6050_enmo_v1`).
* **Residual.** Misclassified activity can lead to missed or unnecessary alerts. This is evaluated with scripted bench scenarios only.

### L-14 Bench-only hardware testing
* **Limitation.** The hardware is tested on the bench only. There is no human-connected electrical testing until electrical safety is verified and ethics approval is granted (security §7–§8). Firmware work has not started, and the ESP32 Arduino core is not yet installed (Phase 1 records only the installed `arduino:avr` core).
* **Impact.** Phase 1 contains **no** wearable physiological recordings. Later wearable data will come from bench sources or simulation unless approval is obtained.
* **Mitigation.** PLANNED: a simulator (Phase 2) that is clearly labelled `data_origin = simulated`, and bench tests with signal sources.
* **Residual.** No real-world wearable performance data.

### L-15 Device time
* **Limitation.** Device timestamps rely on SNTP. Clocks may drift or be unsynchronised after a reboot without Wi-Fi.
* **Mitigation.** PLANNED: device payloads carry `time_source` (`sntp`, `rtc` or `unsynced`), and unsynchronised payloads send `uptime_ms`. The backend never overwrites the device timestamp, records `received_at`, and marks estimated times with `timestamp_quality = "estimated"` (contracts §1.2).

## 5. Data availability and provenance

### L-16 Local clinical data (National Hospital Kandy) is pending
* **Limitation.** Access to NHK data has not been granted. No local records are assumed or fabricated.
* **Impact.** There is no validation on the target population.
* **Mitigation.** POLICY: the system and documents do not depend on NHK data. Any future use requires approvals and a separate data-protection plan.

### L-17 Simulated data
* **Limitation.** Simulator output (Phase 2) exercises the pipeline but has no clinical ground truth.
* **Mitigation.** IMPLEMENTED in the contracts: provenance fields `data_origin` and `delivery_mode` (TDR-014). PLANNED: user interfaces badge simulated data, and evaluation never reports simulated data as clinical performance.

### L-18 No synchronised multi-modal clinical dataset
* **Limitation.** None of the datasets in scope (PTB-XL, and optionally MIT-BIH or Cleveland Heart Disease) contains synchronised wearable ECG, SpO₂, temperature and activity for the same patients.
* **Impact.** The alert rules for vital signs cannot be validated on real outcomes.
* **Mitigation.** POLICY: datasets are never combined into synthetic "patients" (DR-13). Alert thresholds are configurable research parameters stored with each alert and reviewed by the clinical supervisor (contract C10).
* **Residual.** Alert evaluation measures software behaviour in defined scenarios, not clinical sensitivity.

## 6. Explainability and evaluation (Phases 3–4)

### L-19 What SHAP and LIME can show
* **Limitation.** SHAP and LIME describe how the **model** uses its features, not the physiology. Attributions depend on the background data (SHAP) and on random perturbations (LIME). Agreement between the two methods does not prove that either is correct.
* **Mitigation.** PLANNED:
  * SHAP additivity check on every explanation (contract C8);
  * seeded LIME, with stability measured across seeds (C9);
  * agreement metrics (top-k Jaccard, Spearman rank correlation, sign agreement);
  * patient narratives that never state a diagnosis.

### L-20 Statistical uncertainty
* **Limitation.** The test fold (fold 10) holds **2,198** records and is evaluated once per frozen model.
* **Mitigation.** PLANNED: bootstrap confidence intervals for every reported metric. Model comparisons report uncertainty, not single numbers.

### L-21 Alerting and usability are not clinically evaluated
* **Limitation.** False-positive suppression and alert prioritisation will be evaluated with simulated, replayed and bench scenarios. Clinical utility, real-world alarm fatigue and patient outcomes are not measured. Any study with clinicians or patients would require ethics approval, and none has been run.
* **Mitigation.** Alert outcomes (`resolution.outcome`) are recorded so that false-positive rates can be measured in the scenarios that are run.

## 7. Engineering and environment

| ID | Limitation | Mitigation / status |
|---|---|---|
| L-22 | **Native iOS build blocked.** Xcode 27.2 first-launch tasks and the iOS simulator platform are missing. `flutter build ios --simulator` fails because `CoreSimulator.framework` is not installed. | Flutter Web on `localhost:3000` is the verified fallback. USER ACTION: `sudo xcodebuild -runFirstLaunch` and `xcodebuild -downloadPlatform iOS` (see [PROJECT_STATUS.md](../../PROJECT_STATUS.md)). |
| L-23 | **One development machine.** `requirements-lock.txt` was generated on macOS 26.6.1, arm64, Python 3.11.18. Other operating systems and architectures have not been tested. | Exact versions are recorded ([reproducibility](../architecture/reproducibility.md)). A rebuild on another platform must be verified, not assumed. |
| L-24 | **Development-grade configuration.** SQLite, development HTTP servers, an anonymous MQTT broker bound to `127.0.0.1`, no TLS, and no login endpoints yet. | Suitable for local research only (security §9). Authentication, RBAC and an authenticated TLS broker configuration are planned before any device or user connects. |
| L-25 | **Test scope.** Phase 1 tests cover the implemented foundation only. Python branch coverage of `backend` and `ml_engine` is 62 %: the backend modules are mostly at 100 %, while `ptbxl.py` (31 %) and `downloader.py` (52 %) are partly exercised through real CLI runs instead of unit tests. There are no load or performance tests yet. | Coverage is reported honestly, not padded. Inference and XAI latency tests are planned for Phases 2–4. |
| L-26 | **Research objectives are working definitions.** RO1–RO5 were inferred from the project brief. | USER ACTION: replace them with the approved proposal wording ([system architecture §2](../architecture/system-architecture.md#2-research-objectives-and-architectural-mapping)). |
| L-27 | **Timeline.** The demonstration is on 20 December 2026, followed by one week for optimisation and submission. | Work is prioritised by research objective. Anything not implemented by submission remains labelled PLANNED in the [RTM](requirements-traceability-matrix.md). |
| L-28 | **Web font fallback.** The Heart Guard web build bundles only the Roboto font. Text with glyphs Roboto lacks, such as emoji or Sinhala and Tamil script, would make the Flutter engine download fallback fonts from Google Fonts. That would disclose usage to a third party and fail offline. The current screens trigger no such request ([`ui_network_check.txt`](../evidence/phase1/ui_network_check.txt)). | Avoid such glyphs, or bundle the required fonts and point the engine's `fontFallbackBaseUrl` at a local path before adding localised patient text. Repeat the network check after interface changes (TDR-016). |
