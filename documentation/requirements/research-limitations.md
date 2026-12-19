# Research Limitations

| Item | Value |
|---|---|
| Document status | v1.2, end of Phases 7–8 (19 December 2026). v1.1 covered Phases 2–3; v1.0 covered Phase 1 foundation. Reviewed at the end of every phase. |
| Purpose | Records what this project can and cannot claim, why, and how each limitation is mitigated. |
| Related | [System architecture](../architecture/system-architecture.md) · [Data flow R2–R3](../architecture/data-flow.md) · [TDR-011 to TDR-014, TDR-024 to TDR-054](../architecture/technical-decision-records.md) · [Dataset selection](dataset-selection-and-justification.md) · [ECG preprocessing](../architecture/ecg-preprocessing-pipeline.md) · [Feature engineering](../architecture/feature-engineering.md) · [Security, privacy and ethics](../architecture/security-privacy-ethics.md) · [Reproducibility](../architecture/reproducibility.md) · [RTM](requirements-traceability-matrix.md) · [Phase 7/8 results](../evidence/phase7-phase8-research-results.md) |

Each limitation lists its **impact** on the conclusions, the **mitigation** (marked IMPLEMENTED or PLANNED) and the **residual** limitation that remains after mitigation. Figures below were measured from actual PTB-XL 1.0.3 files/processed outputs on 18 December 2026 unless marked as a historical Phase 1 snapshot. They are descriptive dataset/processing facts, not model-performance results.

**Superseded Phase 1 snapshot (retained for audit):** Phase 1 reported Python branch coverage 62% for `backend+ml_engine` and no processed feature tables. As of Phase 2–3 completion, processed Pathway A/B feature tables exist (397/45 features, 19,920 primary-cohort rows) and the full regression suite passes (244 pytest + 5 PHPUnit + 15 Flutter tests). The full `backend+ml_engine` branch-coverage figure is 57% because low-coverage CLI/report/figure/orchestration modules are included; critical implemented research/backend modules have targeted tests and higher coverage (see Phase 2–3 testing report).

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
* **Limitation.** The hardware is tested on the bench only. There is no human-connected electrical testing until electrical safety is verified and ethics approval is granted (security §7–§8).
* **Impact.** **Phase 2–3 status:** there were **no** wearable physiological recordings. **Phase 7 status (19 December 2026):** a Python wearable simulator and source-modular ESP32 firmware exist, but firmware compile/upload/hardware verification were **not** executed (no PlatformIO, no Arduino CLI, no confirmed ESP32 board/ADC wiring) and there is still **no** real wearable physiological recording.
* **Mitigation.** IMPLEMENTED (Phase 7): `wearable/simulator/` publishes C3/C4 envelopes with explicit `data_origin`, `delivery_mode`, `simulator_scenario` ; no synthetic ECG waveform (ECG topic carries only public PTB-XL mV replay); `ml_engine/multimodal/` continues to block supervised training on fabricated paired sensor data (TDR-041). Source modularity is in `wearable/firmware/src/`, but it is not a hardware verification claim.
* **Residual.** No real-world wearable performance data, no compiled firmware artefact, no bench ADC capture, and no device-derived research features. The simulator is a local research/demo transport path only.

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
* **Limitation.** The test fold (fold 10) holds **2,198** records across all records and is evaluated once per frozen model. In the primary cohort the test partition contains **2,010** records from 1,768 patients (414 MI / 1,596 non-MI); some patients contribute multiple records (L-37).
* **Mitigation.** PLANNED: bootstrap confidence intervals for every reported metric, resampled at the patient level where records are clustered. Model comparisons report uncertainty, not single numbers.

### L-21 Alerting and usability are not clinically evaluated
* **Limitation.** False-positive suppression and alert prioritisation will be evaluated with simulated, replayed and bench scenarios. Clinical utility, real-world alarm fatigue and patient outcomes are not measured. Any study with clinicians or patients would require ethics approval, and none has been run.
* **Mitigation.** Alert outcomes (`resolution.outcome`) are recorded so that false-positive rates can be measured in the scenarios that are run.

## 7. Engineering and environment

| ID | Limitation | Mitigation / status |
|---|---|---|
| L-22 | **Native iOS build blocked.** Xcode 27.2 first-launch tasks and the iOS simulator platform are missing. `flutter build ios --simulator` fails because `CoreSimulator.framework` is not installed. | Flutter Web on `localhost:3000` is the verified fallback. USER ACTION: `sudo xcodebuild -runFirstLaunch` and `xcodebuild -downloadPlatform iOS` (see [PROJECT_STATUS.md](../../PROJECT_STATUS.md)). |
| L-23 | **One development machine.** `requirements-lock.txt` was generated on macOS 26.6.1, arm64, Python 3.11.18. Other operating systems and architectures have not been tested. | Exact versions are recorded ([reproducibility](../architecture/reproducibility.md)). A rebuild on another platform must be verified, not assumed. |
| L-24 | **Development-grade configuration.** SQLite, development HTTP servers, an anonymous MQTT broker bound to `127.0.0.1`, no TLS, and no login endpoints yet. | Suitable for local research only (security §9). Authentication, RBAC and an authenticated TLS broker configuration are planned before any device or user connects. |
| L-25 | **Test scope.** Phase 1 tests covered the implemented foundation only (Python branch coverage 62 %; `ptbxl.py` 31 % and `downloader.py` 52 % partly exercised via real CLI runs). **SUPERSEDED figures (Phase 2–3, v1.1):** 244 pytest + 5 PHPUnit + 15 Flutter tests now pass; full `backend+ml_engine` branch coverage is **57 %** with a broader denominator, and targeted coverage of critical implemented modules is **89 %** (see the [Phase 2–3 testing report](../testing/phase2-phase3-testing-report.md)). There are still no load or ML-inference latency tests. | Coverage is reported honestly, not padded; the Phase 1 62 % figure is retained only as a historical snapshot and is not comparable after the Phase 2/3 code expansion. Inference and XAI latency tests are planned for Phase 4. |
| L-26 | **Research objectives are working definitions.** RO1–RO5 were inferred from the project brief. | USER ACTION: replace them with the approved proposal wording ([system architecture §2](../architecture/system-architecture.md#2-research-objectives-and-architectural-mapping)). |
| L-27 | **Timeline.** The demonstration is on 20 December 2026, followed by one week for optimisation and submission. | Work is prioritised by research objective. Anything not implemented by submission remains labelled PLANNED in the [RTM](requirements-traceability-matrix.md). |
| L-28 | **Web font fallback.** The Heart Guard web build bundles only the Roboto font. Text with glyphs Roboto lacks, such as emoji or Sinhala and Tamil script, would make the Flutter engine download fallback fonts from Google Fonts. That would disclose usage to a third party and fail offline. The current screens trigger no such request ([`ui_network_check.txt`](../evidence/phase1/ui_network_check.txt)). | Avoid such glyphs, or bundle the required fonts and point the engine's `fontFallbackBaseUrl` at a local path before adding localised patient text. Repeat the network check after interface changes (TDR-016). |


## 8. Phase 2–3 implementation findings (added in v1.1)

The items below record findings from the actual Phase 2–3 PTB-XL processing run and QA outputs. They do not change the claims boundary in §1. IDs L-29–L-41 are the Phase 2–3 limitation IDs cross-referenced by the dataset-selection, preprocessing, feature-engineering and technical-decision records. All figures were computed from the processed v1 outputs or the raw PTB-XL 1.0.3 files on 18 December 2026.

### L-29 Ultra-short HRV is not clinical HRV
* **Limitation.** Every record is a 10 s, 100 Hz window containing about 11 beats on average (median 11, range 2–30). SDNN- and RMSSD-like descriptors from one 10 s window are *ultra-short* estimates with large sampling variability, not the standard 5-min or 24-h clinical HRV measures (Task Force, 1996).
* **Impact.** RR descriptors must not be interpreted as measures of autonomic tone or compared with clinical HRV reference ranges; one missed or extra beat changes them substantially.
* **Mitigation.** IMPLEMENTED: variability requires at least 5 RR intervals (3 for basic values); implausible intervals (outside 0.25–2.0 s) are excluded; LF/HF are neither computed nor claimed; the feature dictionary names the descriptors as non-clinical (TDR-040). Fold-9 heart-rate agreement is MAE 1.08 bpm (Pathway A) and 1.24 bpm (Pathway B).
* **Residual.** No clinical HRV validation was performed.

### L-30 100 Hz limits timing resolution and morphology fidelity
* **Limitation.** A 100 Hz sampling rate gives 10 ms timing resolution and attenuates high-frequency QRS detail. Single-pass causal filtering can also distort the ST segment, which is central to MI.
* **Impact.** QRS/QT/ST measurements are approximate, and a naive device filter would not match the research features.
* **Mitigation.** IMPLEMENTED: zero-phase 0.5–40 Hz filtering with an ST-distortion study on 600 seeded training records. The pipeline filter changed the ST-J0 category in 4.21 % of lead measurements (no high-pass: 4.36 %), against 31.98 % for a causal 0.5 Hz filter. Windowed zero-phase filtering for the device is specified (TDR-039).
* **Residual.** 10 ms quantisation and measurement uncertainty remain; no manual expert interval annotations were used (see L-31).

### L-31 The delineation reference is an algorithm, not ground truth
* **Limitation.** Agreement is measured against the GE 12SL measurements in PTB-XL+ 1.0.1 (computed from the 500 Hz recordings), not cardiologist-adjudicated interval annotations.
* **Impact.** Agreement quantifies consistency with one commercial algorithm, not absolute measurement truth.
* **Mitigation.** IMPLEMENTED: the reference is named explicitly in `results/metrics/delineation_validation_summary.json`; the only tuned parameter (QRS slope fraction 0.08) was selected on 1,000 seeded training records; reporting used fold 9 only; fold 10 was untouched. On fold 9, Pathway A QRS MAE is 6.39 ms (83.2 % within 10 ms) and QT shows a reported, uncorrected bias of -22.22 ms.
* **Residual.** Bias relative to expert annotation is unknown; QT-dependent features carry the reported negative bias.

### L-32 Missingness and soft quality flags are class-dependent
* **Limitation.** Morphology values are missing more often in MI records because of low-amplitude T waves and failed delineation. In the training partition (15,901 rows), Pathway B QT/QTc is missing in 38.2 % of MI against 13.2 % of non-MI records, and Q/R/S/ST features in 4.78 % against 1.71 %; the largest Pathway A class gap is lead II morphology (2.27 % vs 1.45 %). The QRS plausibility gate (40–200 ms) set 175 Pathway A and 229 Pathway B records to NaN.
* **Impact.** Row-wise deletion would remove MI records preferentially; naive imputation can hide label-correlated information.
* **Mitigation.** IMPLEMENTED: missing values are retained as NaN, class-wise missingness is reported in `reports/missingness_train_pathway_{A,B}.*`, and no row is deleted from the ML-ready tables. PLANNED: train-fold-only imputation plus explicit missing indicators; sensitivity analyses.
* **Residual.** Missingness remains informative and may affect generalisation and attribution.

### L-33 An absent MI statement is not proof that MI is absent
* **Limitation.** The primary negative class is "no MI statement at any likelihood but at least one diagnostic statement", so it includes other abnormalities: 6,406 of 15,919 negatives (40.2 %) carry non-MI abnormalities such as ST/T changes, conduction disturbances or hypertrophy.
* **Impact.** This is an ECG-label classification task, not a rule-out of disease; the negative class is not "healthy".
* **Mitigation.** IMPLEMENTED: a separate, flagged MI-versus-pure-normal sensitivity cohort (13,042 rows: 4,132 MI / 8,910 normal) is available; negative subtypes are recorded in `labels/label_mapping_report.md`.
* **Residual.** The headline result refers to the realistic mixed-negative cohort; clinical specificity cannot be inferred from it.

### L-34 The windowed device pathway is designed but not implemented for real hardware
* **Limitation.** The real-time wearable design buffers a 10 s window and applies zero-phase filtering before computing morphology features, so its features match the research pipeline. A **Python simulator** can replay a public PTB-XL record as windowed research-pathway ECG metadata/requests, but edge-beat handling and the on-device/firmware windowed pathway have not been implemented or bench-tested.
* **Impact.** Device morphology features are not yet comparable with the research features; minimum feature latency is one 10 s window. Simulator replay proves software-path behaviour only, not wearable acquisition behaviour.
* **Mitigation.** IMPLEMENTED: the design is fixed in TDR-039 and preprocessing §8; Phase 7 adds a calibrated PTB-XL simulator replay (`ecg_id=3`, 1000x12/100 Hz/Lead II, mV), null/zero-preserving telemetry, and backfill dedupe evidence. PLANNED: implement and bench-test windowed zero-phase extraction on confirmed hardware before any wearable inference claim.
* **Residual.** No device-derived research features exist yet. Raw ADC ECG is not an inference input; only calibrated replay mV or precomputed research feature vectors are accepted by the implemented inference paths.

### L-35 The INJ\* subendocardial-injury codes are diagnostic ambiguity
* **Limitation.** Five of the 14 statements in the official MI diagnostic class (`INJAS`, `INJAL`, `INJIL`, `INJIN`, `INJLA`) describe subendocardial injury rather than infarction. 208 primary positives qualify only through these codes.
* **Impact.** A small part of the positive label rests on a statement that is not an unambiguous infarction diagnosis.
* **Mitigation.** IMPLEMENTED: the codes are kept because they belong to the official SCP MI class, and the strict (likelihood 100) and any-MI variants are retained for Phase 4 sensitivity analyses so the effect can be measured.
* **Residual.** Label ambiguity cannot be removed from the primary definition.

### L-36 Age and sex are confounders, not features
* **Limitation.** MI records are older (median 68 years) and more male (62.8 %) than non-MI records (median 59, 48.4 % male). Using raw demographic features could let the model learn population structure instead of ECG morphology.
* **Impact.** Unadjusted performance may partly reflect demographic confounding.
* **Mitigation.** IMPLEMENTED: PTB-XL's de-identification age code 300 is set to 90 with `age_censored = True` (293 records); height and weight are unused; age and sex are stored as covariate columns and excluded from both feature schemas (TDR-044).
* **Residual.** Phase 4 must analyse performance by age and sex rather than treat these covariates as model inputs.

### L-37 Multiple recordings per patient create within-partition dependence
* **Limitation.** PTB-XL has 2,111 patients with more than one recording (5,041 records). Across all records, 1,694 such patients are in training, 189 in validation and 228 in test; in the primary cohort the counts are 1,429, 158 and 192.
* **Impact.** Treating records as independent would overstate confidence; a naive random split would leak patient identity.
* **Mitigation.** IMPLEMENTED: official patient-level folds are used (1–8 train, 9 validation, 10 test) with 0 patient overlap, and grouped CV uses `cv_fold = strat_fold` in training only.
* **Residual.** Within-partition dependence remains; Phase 4 should use patient-aware aggregation or uncertainty where appropriate.

### L-38 A single lead II has a territory blind spot
* **Limitation.** Lead II faces the inferior wall. Of the 4,132 primary MI records, 2,241 (54.2 %) carry a qualifying inferior statement and 996 (24.1 %) a lateral one (MI statements, likelihood >= 50); 1,891 (45.8 %) have no inferior statement and 1,435 (34.7 %) have neither inferior nor lateral. These are mainly anterior/anteroseptal infarctions visible in V1–V4.
* **Impact.** Pathway B is expected to be less sensitive to anterior MI than the 12-lead benchmark; this is a property of single-lead monitoring, not a pipeline defect.
* **Mitigation.** IMPLEMENTED: the lead choice is explicit and provisional (TDR-024), and Pathway A is retained as the 12-lead reference. PLANNED: Phase 4 reports Pathway B sensitivity stratified by MI territory on fold 9.
* **Residual.** No single-lead wearable model can cover all MI territories.

### L-39 Feature redundancy is retained for Phase 4
* **Limitation.** In the training partition, 120 Pathway A and 16 Pathway B feature pairs have Spearman |rho| >= 0.95 (for example `rms_mv`/`energy_mv2s` and `hr_bpm`/`rr_median_ms`).
* **Impact.** Redundant features can destabilise coefficients and split SHAP attributions.
* **Mitigation.** IMPLEMENTED: correlated pairs are listed in `reports/high_correlation_pairs_train_pathway_*.{csv,parquet}`; no feature is removed using validation or test data. PLANNED: regularisation, feature-group ablations and group-level attribution in Phase 4.
* **Residual.** Redundancy remains in the released schemas.

### L-40 Out-of-range QTc values are retained and flagged
* **Limitation.** QTc fell outside 250–700 ms in 2 of 19,734 Pathway A values (Bazett) and in 35 (Bazett) and 14 (Fridericia) of 16,247 Pathway B values, mostly over-correction at high heart rates.
* **Impact.** Extreme QTc values can distort scaling and distance-based models.
* **Mitigation.** IMPLEMENTED: the 57-check QA reports these as warnings, removes nothing and records the values; the feature QA passed with 1 warning (A) and 2 warnings (B), 0 failures. PLANNED: robust scaling or clipping fitted inside training folds only.
* **Residual.** The implausible values remain in the distributed tables by design.

### L-41 The AD8232 gain is uncalibrated for the mV features
* **Limitation.** The AD8232 front end's gain depends on the board variant and is uncalibrated, so device samples are arbitrary units. Pathway B nevertheless uses absolute calibrated mV features, because ST-deviation and Q-wave criteria are defined in mV; this departs from TDR-012's amplitude-normalisation proposal.
* **Impact.** Pathway B performance on PTB-XL is an upper bound, not an estimate, for wearable performance; applying the mV features to raw device counts would be invalid.
* **Mitigation.** IMPLEMENTED: 22 of the 45 single-lead features are gain-insensitive (intervals, ratios, counts) and are identified in the feature dictionary; TDR-012 is partly superseded by TDR-024 and the lead choice is a single configuration value. PLANNED before any wearable inference: bench-calibrate the analogue chain in mV, or train and report an amplitude-invariant sub-schema.
* **Residual.** No paired wearable dataset exists, so device-domain performance is unvalidated.

### L-42 Fast-profile model selection is bounded

* **Observation.** The executed `phase4-fast-20261218` run used 3 randomised-search iterations, 3 grouped CV splits and 200 patient-clustered bootstrap repetitions. The extended profile exists but was not executed in this run.
* **Impact.** Reported metrics are real held-out measurements for the frozen fast-profile models, not evidence that the hyperparameters are globally optimal.
* **Mitigation / next step.** Run `config/phase4_extended.json` after the demonstration week and compare only through a new frozen manifest; do not retune on fold 10.

### L-43 Wearable single-lead target shortfall is reported, not hidden

* **Observation.** On the sealed fold-10 evaluation, Pathway B primary models achieved ROC-AUC 0.811–0.831 (below the 0.85 research target) with recall 0.771–0.821. Clinical Pathway A models achieved ROC-AUC 0.906–0.959; recall met 0.85 for random forest and XGBoost only.
* **Impact.** The single-lead PTB-XL proxy does not support a wearable diagnostic-performance claim, and the clinical proxy does not support post-discharge ACS prediction.
* **Mitigation / next step.** Keep Pathway B labelled as technical feasibility only; use calibration/thresholds for research comparison; require real wearable-signal and clinical validation before any deployment claim.

## 9. Phase 7–8 limitations (added in v1.2, 19 December 2026)

### L-44 No real-patient synchronisation in the wearable simulator

* **Limitation.** The Phase 7 Python simulator emits labelled C3/C4 telemetry and calibrated PTB-XL Lead II ECG metadata/requests from scripts. It does not capture any real-patient ECG, vitals or symptom stream, and does not create synchronised multi-modal clinical records.
* **Impact.** All scenario evidence (A–E, backfill, null/zero preservation) demonstrates software transport, validation and persistence behaviour, not clinical ground truth.
* **Mitigation.** IMPLEMENTED: explicit `data_origin`/`delivery_mode`/scenario provenance; frozen PTB-XL `ecg_id=3` replay (1000x12/100 Hz/Lead II, mV); no fabricated NHK data. POLICY: DR-13 still forbids combining unrelated records into synthetic patients.
* **Residual.** Synchronised real-patient multi-modal validation remains unavailable (L-16, L-18).

### L-45 Firmware is source-modular but uncompiled and unverified on hardware

* **Limitation.** ESP32 source was reorganised into modules in Phase 7, but no compile or upload was executed: PlatformIO and Arduino CLI are unavailable, the exact board variant and ADC wiring are unconfirmed, and no ESP32 hardware was verified.
* **Impact.** Firmware behaviour, ADC gain, sensor drivers, Wi-Fi reconnection and backfill on real hardware remain unverified. No bench or human-connected test result exists.
* **Mitigation.** IMPLEMENTED: source modularity and documented build prerequisites. PLANNED: install the Espressif core/PlatformIO, confirm board/wiring, compile, upload, then run bench-only tests with signal sources (U4/U7).
* **Residual.** No firmware artefact or hardware measurement supports the device requirements.

### L-46 The versioned contextual research policy is not clinically validated

* **Limitation.** `cardiomon-contextual-research@1.0.0` is a transparent, pure research rule engine combined with a persistence service. Its thresholds and rules were not derived or validated on clinical outcomes.
* **Impact.** Contextual decisions demonstrate deterministic software behaviour in scripted scenarios only; they cannot estimate clinical sensitivity, specificity or patient benefit.
* **Mitigation.** IMPLEMENTED: explicit policy version and route traces; stored-ECG inference is an explicit route; no inference occurs inside MQTT callbacks/worker; ECG metadata is preserved across MQTT. POLICY: no combined clinical risk probability, diagnosis, emergency triage or recovery claim.
* **Residual.** Clinical validation, clinician review and ethics approval remain future work (L-16, L-21).

### L-47 Poor ECG quality and missing physiology are separate findings

* **Limitation.** In the Phase 8 engine, insufficient ECG quality yields `ECG_SIGNAL_INSUFFICIENT` with **no inference**; a missing physiology row yields `PHYSIOLOGICAL_DATA_MISSING` and/or `SENSOR_DISCONNECTED`. These are distinct findings, not a low-confidence combined risk score.
* **Impact.** The engine does not fill gaps by guessing or convert a failed input into a diagnosis; a missing context row must not be read as a normal measurement.
* **Mitigation.** IMPLEMENTED: explicit finding codes and no inference on insufficient ECG; telemetry preserves `null` versus `0`; repeated events update the active alert within cooldown, and manual resolution is recorded.
* **Residual.** Rule thresholds are research parameters and require clinical review before any clinical use.

### L-48 Single end-to-end latency observation is not a benchmark

* **Limitation.** The Phase 8 demo transcript records one local end-to-end observation (`demo_latency.json`, n=1). It is not a repeated, distributed or hardware latency study.
* **Impact.** No percentile, tail-latency, throughput, real-device or network-impaired performance claim can be made from it.
* **Mitigation.** IMPLEMENTED: the observation is stored as evidence and labelled as a single demonstration measurement. Component-level SHAP/LIME and API latencies from Phases 5–6 remain separately reported.
* **Residual.** Robust latency and load benchmarking remain future work.

### L-49 Frozen models and threshold remain unchanged in Phases 7–8

* **Limitation.** The Phase 7/8 work added simulator, contextual and persistence paths; it did not retrain models, redownload PTB-XL, rerun feature extraction or change the frozen threshold.
* **Impact.** No new model accuracy or calibration claim is introduced. `B_single_lead__random_forest__v1` remains pinned at threshold `0.15085023184503468`; `A_multilead__xgboost__v1` remains pinned unchanged.
* **Mitigation.** IMPLEMENTED: explicit model allow-list, checksum verification and demo scores (`0.13908850177418533` below threshold / `0.2746845245952815` above threshold) recorded as research replay results.
* **Residual.** Clinical utility remains unvalidated (L-01, L-43).
