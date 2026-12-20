# Requirements Traceability Matrix (RTM)

| Item | Value |
|---|---|
| Document status | v1.4, end of Phase 14 (20 December 2026). §9 supersedes the E and F status cells in §1 for Phases 9–14. v1.3 covered Phases 7–8; v1.2 covered Phase 6; v1.1 covered Phases 2–3; v1.0 covered Phase 1. Updated at the end of every phase. |
| Sources | Project brief §3 (requirements A–G), §4 (dataset requirements), §5 (Phase 1 tasks), §6 (quality standards) |
| Objectives | RO1–RO5 as defined in [system architecture §2](../architecture/system-architecture.md#2-research-objectives-and-architectural-mapping). These are working definitions, to be replaced with the approved proposal wording. |

**Status values:**

* **IMPL**: implemented and verified, with evidence.
* **PARTIAL**: the foundation is implemented, the full requirement is not.
* **SPEC**: the design or contract is specified, but there is no code yet.
* **PLANNED**: scheduled for the phase shown.
* **BLOCKED**: waiting for a user action.
* **POLICY**: a constraint that is enforced by documented rules and review.

**Phase:** P1 foundation · P2 data, models and core API · P3 firmware, integration and UIs · P4 evaluation and submission · P5 explainability execution · P6 backend integration · P7 wearable simulator and firmware source · P8 contextual research decisions and end-to-end demo.

**Verification methods:**

* **T**: automated test.
* **I**: inspection (code, configuration or documents).
* **D**: demonstration.
* **E**: experiment with a recorded manifest.
* **B**: bench test of the hardware.

---

## 1. Functional requirements

### A. Wearable cardiovascular monitoring device (RO1)

| ID | Requirement | Design reference | Phase | Status | Verification and evidence |
|---|---|---|---|---|---|
| FR-A01 | ECG acquisition (AD8232) | Contract C3, TDR-007 | P3 | SPEC | B: bench signal source |
| FR-A02 | Heart rate monitoring | C4 `heart_rate` (ECG R–R) and `pulse_rate` (PPG), kept separate | P3 | SPEC | B |
| FR-A03 | SpO₂ monitoring (MAX30102) | C4 `spo2` | P3 | SPEC | B (not clinically calibrated, see limitations) |
| FR-A04 | Skin temperature (DS18B20) | C4 `skin_temperature` (skin, not core) | P3 | SPEC | B |
| FR-A05 | Activity detection (MPU6050) | C4 `activity` (`class`, `movement_index`, `posture`) | P3 | SPEC | B, T (classifier unit tests) |
| FR-A06 | Signal quality assessment | C5, `ml_engine/preprocessing/quality.py` | P2 (research), P3 (device), P7 simulator, P8 engine | PARTIAL | T: `test_preprocessing.py`, `test_feature_qa.py`. E: `results/metrics/signal_quality_summary.json`; P7 evidence JSONL preserves SQI/quality metadata; P8 poor-quality demo returns `ECG_SIGNAL_INSUFFICIENT` with no inference. Device-side SQI extraction on real ADC still PLANNED. |
| FR-A07 | Timestamped readings | Contracts §1.2 (UTC epoch ms, `time_source`) | P3, P7 simulator | PARTIAL | T: timestamp/schema validation in `tests/wearable/test_phase7.py`; simulator C3/C4 envelopes carry UTC epoch-ms and provenance. Device clock/SNTP behaviour still B only. |
| FR-A08 | MQTT communication | [MQTT conventions](../architecture/mqtt-topic-conventions.md), TDR-004 | P1 broker, P3 device, P6 subscriber, P7 simulator | PARTIAL | T: `tests/infrastructure/test_mqtt_pubsub.py` (20/20 QoS 1 in order); `test_mqtt_ingestion_via_broker`; 10/10 QoS 1 loopback in P6; P7 scenarios A–E publish QoS 1 with paho MQTT to the local broker. Firmware Wi-Fi/MQTT path remains SPEC; PubSubClient is QoS 0. |
| FR-A09 | Wi-Fi reconnection | C6 | P3 firmware | SPEC | B (forced access-point outage); P7 simulator does not exercise device Wi-Fi. |
| FR-A10 | Offline SD-card buffering | MQTT conventions §2.3, `backfill/*` | P3 firmware, P7 simulator | PARTIAL | P7 backfill scenario emits `delivery_mode = backfill` with identity/dedupe evidence (`sim_a_evidence.jsonl`); on-device SD buffering still SPEC/B. |
| FR-A11 | Automatic data recovery (backfill) | `delivery_mode = backfill` (TDR-014) | P3, P7 simulator | PARTIAL | T: P7 backfill 3 deduped rows and C4 identity/dedupe; `test_mqtt_ingestion_via_broker` idempotence. Firmware-initiated recovery remains unverified (L-45). |
| FR-A12 | Device connectivity monitoring | C6 (retained status, LWT, heartbeat) | P3, P7 simulator, P8 engine | PARTIAL | P7 emits connectivity state; P8 missing-row scenario records `SENSOR_DISCONNECTED` in addition to `PHYSIOLOGICAL_DATA_MISSING`. Retained LWT/heartbeat on real firmware still SPEC/B. |
| FR-A13 | Sensor error handling | Contracts §1.4 `missing_reason` | P3, P7 simulator, P8 engine | PARTIAL | T: P7 null/zero preservation; P8 records `PHYSIOLOGICAL_DATA_MISSING` as a separate finding. Device-level sensor-driver error handling remains SPEC/B. |
| FR-A14 | Safe bench testing only, with no human-connected testing before approval | [Security, privacy and ethics §7](../architecture/security-privacy-ethics.md#7-hardware-and-electrical-safety-bench-testing) | All | POLICY | I |

### B. Machine learning engine (RO2)

| ID | Requirement | Design reference | Phase | Status | Verification and evidence |
|---|---|---|---|---|---|
| FR-B01 | Dataset acquisition | `ml_engine/data/`, TDR-011 | P1 | **IMPL** | T: 23 tests in `test_ptbxl_acquisition.py`. I: `ptbxl_verify_records100.txt` (43,605 files, 0 mismatches). |
| FR-B02 | Exploratory data analysis | `ml_engine/pipeline/report.py` | P2 | **IMPL** | E: `results/figures/phase2/`, `results/metrics/phase2_dataset_summary.json`, `results/phase2_phase3_research_summary.md`. |
| FR-B03 | ECG preprocessing | [ECG preprocessing](../architecture/ecg-preprocessing-pipeline.md), TDR-029–TDR-039 | P2 | **IMPL** (research) | T: `test_preprocessing.py`, `test_ptbxl_real_data.py`. E: filtered signals and quality reports in `datasets/processed/ptbxl/v1/quality/`. |
| FR-B04 | Noise filtering | TDR-039 (0.5–40 Hz zero-phase, ST study) | P2 | **IMPL** (research) | T: synthetic-signal tests in `test_preprocessing.py`. E: `results/metrics/st_filter_analysis.json`. |
| FR-B05 | Feature extraction | [Feature engineering](../architecture/feature-engineering.md), TDR-024, TDR-036, TDR-040 | P2 | **IMPL** | T: 32 tests in `test_features.py`. E: 397-feature and 45-feature ML-ready tables (19,920 rows each), `results/metrics/phase3_feature_summary.json`. |
| FR-B06 | Patient-level data splitting | `strat_fold` 1–8/9/10, TDR-026 | P1 verified, P2 used | **IMPL** | T: `test_labels_and_splits.py`. I: `splits/split_manifest.parquet`, 0 patients span partitions; `cv_fold` populated in training only. |
| FR-B07 | Class-imbalance handling within training folds only | R2 control 2 (`imblearn` pipeline); [Phase 4 readiness config](../../config/phase4_readiness.json) | P4 | SPEC | I: `protocol.fit_scope.class_imbalance_handling` is training-folds only; T (leakage tests), E (planned) |
| FR-B08 | Cross-validation | R2 (grouped CV over official folds 1–8) | P2 design, P4 execution | SPEC | I: Phase 4 readiness config declares grouped CV and patient grouping; E (planned) |
| FR-B09 | Hyperparameter optimisation | R2 (search inside the training-fold CV, seeded, logged search space) | P2 design, P4 execution | SPEC | I: Phase 4 readiness config declares seed and per-family search spaces; E (planned) |
| FR-B10 | Four model families: LR, RF, XGBoost, MLP | `ml_engine/models/`; Phase 4 readiness config | P4 | **IMPL (fast profile)** | I/T/E: real PTB-XL training/evaluation executed (`phase4-fast-20261218`); metrics are research-proxy results only. |
| FR-B11 | Model comparison and selection | R2 (threshold and calibration on fold 9, fold 10 evaluated once per frozen model) | P2 design, P4 execution | **IMPL (fast profile)** | I/T/E: frozen manifest/checksum, validation-selected thresholds, one sealed fold-10 evaluation (`results/metrics/phase4/selected_thresholds.json`, `experiment_manifest.json`). |
| FR-B12 | Model persistence | R2 (artefact plus SHA-256, experiment config and lock-file hash). F3 verifies the hash on load. | P2, P6 load verification | **IMPL** | I/T: `backend/services/model_registry.py` verifies manifest sidecar + schema + artifact SHA-256 before load; `FrozenModel` re-checks each artifact. T: `test_manifest_checksum_and_explicit_model_registry`. |
| FR-B13 | Reproducible experiments | [Reproducibility](../architecture/reproducibility.md), TDR-033–TDR-035 | P1–P2 | PARTIAL | I: lock files, checksums, hashed and versioned pipeline configuration, seeds. Model-experiment manifests are Phase 4. |
| FR-B14 | Metrics: accuracy, precision, recall, specificity, F1, ROC-AUC, PR-AUC, confusion matrix, inference latency | R2 (with confidence intervals), `ml_engine/evaluation/` | P4 | **IMPL (fast profile)** | I/T/E: `results/metrics/phase4/*.csv/json`, `documentation/testing/phase4-testing-report.md`, `phase4-fast-20261218` frozen fold-10 evaluation. |

### C. Explainable AI engine (RO3)

| ID | Requirement | Design reference | Phase | Status | Verification and evidence |
|---|---|---|---|---|---|
| FR-C01 | Global feature importance | C8 (global), C9 | P3 | **IMPL** (P5 fast profile) | E: 618 global contribution rows for the two frozen models (`results/metrics/phase5/`). |
| FR-C02 | Individual prediction explanations | C8, C9 linked to `prediction_id` | P3, P6 API | **IMPL** | T/E: SHAP + LIME generated from real predictions; `POST /api/v1/predictions/<id>/explanations`; `test_raw_ptbxl_replay_inference_persistence_and_explanations`. |
| FR-C03 | Positive and negative contributions | C8/C9 `contributions[].direction` | P3 | **IMPL** (P5 fast profile) | T: contribution sorting/ranking tests in `test_phase5_explainability.py`. |
| FR-C04 | SHAP visualisations | — | P3 | PLANNED | D: figures generated in P5; UI view not integrated. |
| FR-C05 | LIME visualisations | — | P3 | PLANNED | D: figures generated in P5; UI view not integrated. |
| FR-C06 | Clinician-level explanations | C8/C9 `narratives.clinician` | P3 | **IMPL** (P5 fast profile) | T: clinician narrative caution-wording test. |
| FR-C07 | Patient-friendly explanations | C8/C9 `narratives.patient` (plain language, no diagnosis) | P3 | **IMPL** (P5 fast profile) | T: patient narrative has no diagnosis claim; API enforces patient-level access including cache hits. |
| FR-C08 | Explanation agreement analysis (SHAP vs LIME) | — | P4/P5 | **IMPL** (fast profile) | E: Jaccard/rank-overlap helpers and metrics in `results/metrics/phase5/`. |
| FR-C09 | Explanation stability analysis | — | P4/P5 | PARTIAL | E: Phase 5 fast-profile stability/permutation measures; extended study deferred. |
| FR-C10 | Explanation latency evaluation | — | P4/P5/P6 | **IMPL** | E: explanation-only latencies in `results/metrics/phase5/`; measured `shap_api_ms` in P6 demo evidence. Not end-to-end alert latency. |
| FR-C11 | Explanations generated only from actual trained models | C8/C9 rules (linked to `prediction_id`, cache keyed on `artifact_sha256`), F3 | P3/P6 | **IMPL** | I/T: cache key includes `artifact_sha256`; wrong-model requests rejected; `test_explanation_failure_is_explicit`; no fabricated explanation on failure. |

### D. Contextual early-warning engine (RO4)

| ID | Requirement | Design reference | Phase | Status | Verification and evidence |
|---|---|---|---|---|---|
| FR-D01 | Experimental classification score | C7 `experimental_score` (TDR-013) | P2, P6 API | **IMPL** | T/E: frozen-model score returned by `POST /api/v1/ecg` with threshold, class and measured latency; labelled uncalibrated in explanation output and docs. |
| FR-D02 | Signal-quality gating | C5 → C10 | P3/P6/P8 | PARTIAL | T: raw ECG rejects unusable lead-II quality (`REJECTED_LOW_QUALITY`); P8 demo returns `ECG_SIGNAL_INSUFFICIENT` with no inference. Rule-level gating is IMPLEMENTED in `cardiomon-contextual-research@1.0.0`; device-side gating still PLANNED. |
| FR-D03 | Activity-aware context | C4 activity → C10 | P3, P8 | PARTIAL | T: activity payload validated; P8 pure policy engine consumes activity context in scripted evaluation. Clinical meaning of activity rules is unvalidated (L-46). |
| FR-D04 | Persistent abnormality detection | [Data flow F4](../architecture/data-flow.md), C10 `trigger.parameters` | P3, P8 | PARTIAL | T/D: versioned policy evaluates contextual events and repeated events update the active alert within cooldown; no clinical persistence validation. |
| FR-D05 | Missing-data handling | Contracts §1.4, [feature engineering §8.2](../architecture/feature-engineering.md#82-missingness-and-informative-missingness) | P2–P3, P6 telemetry, P8 engine | PARTIAL | T: telemetry `null` preserved with `missing_reason` and `0.0` retained as real; P8 demo emits `PHYSIOLOGICAL_DATA_MISSING` and `SENSOR_DISCONNECTED` as separate findings. |
| FR-D06 | Alert prioritisation | C10 `priority` | P3, P6 API, P8 engine | PARTIAL | T/D: seeded alerts carry `priority`; P8 policy sets contextual priority in scripted scenarios. No clinical weighting validation. |
| FR-D07 | False-positive suppression | F4 (minimum SQI, activity context, persistence, suppression rules, de-duplication). C10 `resolution.outcome` measures false positives. | P3, P7/P8 evaluated | PARTIAL | T/D: P7 identity/dedupe and backfill dedupe; P8 cooldown updates active alerts instead of creating duplicates, with manual resolution recorded. No clinical false-positive claim. |
| FR-D08 | Alert history | C10 lifecycle | P3, P6 API, P8 persistence | PARTIAL | T/D: `GET /api/v1/alerts` lists persisted alerts; P8 persistence service stores the `['created','acknowledged','resolved_manually']` transition. Full lifecycle UI still PLANNED. |
| FR-D09 | Clinician acknowledgement | C10 `acknowledged` status with note | P3, P6 API, P8 engine | **IMPL** (backend/policy) | T/D: `POST /api/v1/alerts/<id>/acknowledge` → `acknowledged`; P8 transition includes acknowledged state before manual resolution. UI action planned. |
| FR-D10 | Alert resolution | C10 `resolved` status with outcome | P3, P8 | PARTIAL | T/D: P8 `resolved_manually` transition is recorded in the versioned engine and demo evidence; automatic/clinical recovery is explicitly not claimed. |
| FR-D11 | Audit trail | C10 immutable audit events, [security §4.2](../architecture/security-privacy-ethics.md#42-planned) | P2–P3, P6 API | PARTIAL | T: login/access audit events and `AuditLog` persistence verified in `test_database_relationships_and_audit_persistence`; immutable C10 event stream planned. |
| FR-D12 | Scores never presented as clinically validated probabilities | TDR-013, contract disclaimers | All, P8 | POLICY | I: output_space `positive_class_probability_uncalibrated`, demo/status/docs disclaimers; P8 engine emits no combined clinical risk probability, no diagnosis and no emergency triage. |

### E. Cardio Track clinician dashboard (RO5; also RO3, RO4)

| ID | Requirement | Phase | Status | Verification and evidence |
|---|---|---|---|---|
| FR-E01 | Secure clinician authentication | P3 (backend authentication P2/P6) | PARTIAL | T: backend `POST /api/v1/auth/login` verified; Cardio Track login UI still PLANNED. |
| FR-E02 | Professional healthcare dashboard | P3 | PARTIAL | D: P1 system-status page (`cardio_track_system_status.png`); backend `/dashboard/summary` verified. |
| FR-E03 | Patient registration (C1) | P3, P6 backend | PARTIAL | T: `POST /api/v1/patients` verified; UI form planned. |
| FR-E04 | Patient management | P3, P6 backend | PARTIAL | T: `GET/POST/PATCH /api/v1/patients` verified; UI planned. |
| FR-E05 | Patient search and filtering | P3 | PLANNED | T, D |
| FR-E06 | Individual patient profiles | P3 | PLANNED | D |
| FR-E07 | Live ECG waveform | P3 | PLANNED | D (Chart.js 4.6.3 rendering verified in P1: 151,854 painted canvas pixels) |
| FR-E08 – FR-E11 | Heart rate, SpO₂, temperature and activity monitoring | P3 | PLANNED | D |
| FR-E12 | Historical physiological charts | P3 | PLANNED | D |
| FR-E13 | Experimental risk assessment (labelled as an experimental score) | P3, P6 backend | PARTIAL | T/I: `POST /api/v1/ecg` returns a labelled uncalibrated score; UI risk view planned. |
| FR-E14 | Alert management | P3, P6 backend | PARTIAL | T: `GET /alerts`, `POST /alerts/<id>/acknowledge`; UI management planned. |
| FR-E15 / FR-E16 | SHAP and LIME explanation views | P3, P6 backend | PARTIAL | T: SHAP/LIME endpoints and retrieval verified; Cardio Track views still PLANNED. |
| FR-E17 | Device management | P3, P6 backend | PARTIAL | T: `GET/POST /api/v1/devices` and `/devices/<id>/assign` verified; UI planned. |
| FR-E18 | Patient symptom reports | P3 | SPEC (C11) | D |
| FR-E19 | Weight history | P3 | SPEC (C12) | D |
| FR-E20 | Reports and exports | P3–P4 | PLANNED | T, D |
| FR-E21 | User management | P3 | PLANNED | T, D |
| FR-E22 | Audit log view | P3 | PLANNED | D |
| FR-E23 | Responsive layouts | P1–P3 | PARTIAL | D: status page at 500 px and 1280 px (`cardio_track_system_status_narrow_500px.png`) |
| FR-E24 | Real backend data only, no hard-coded values presented as live | All | **IMPL** (P1 page) | T: `SystemStatusTest` (4 tests). D: live health values. |

### F. Heart Guard patient application (RO5; also RO3)

| ID | Requirement | Phase | Status | Verification and evidence |
|---|---|---|---|---|
| FR-F01 | Secure patient authentication | P3, P6 backend | PARTIAL | T: backend patient login and patient-isolation tests verified; Heart Guard login UI still PLANNED. |
| FR-F02 | Patient profile | P3 | PLANNED | D |
| FR-F03 | Wearable device association | P3 | SPEC (C2) | T, D |
| FR-F04 | Device connectivity status | P3 | SPEC (C6) | T, D |
| FR-F05 | Physiological monitoring | P3 | PLANNED | D |
| FR-F06 | Historical readings | P3 | PLANNED | D (fl_chart 1.3.2 latency chart already renders on the P1 status screen) |
| FR-F07 | Monitoring notifications | P3 | PLANNED | D |
| FR-F08 | Symptom reporting | P3, P6 backend | PARTIAL | T: `GET/POST /patients/<id>/symptoms` verified; Heart Guard form planned. |
| FR-F09 | Weight recording | P3, P6 backend | PARTIAL | T: `GET/POST /patients/<id>/weights` verified; Heart Guard form planned. |
| FR-F10 | Patient-friendly explanations | P3, P6 backend | PARTIAL | T: patient narrative generated and patient-level access enforced; Heart Guard view planned. |
| FR-F11 | Privacy and consent information | P3 | SPEC (C1 consent) | D, I |
| FR-F12 | Settings | P3 | PLANNED | D |
| FR-F13a | Flutter Web demonstration fallback on `localhost:3000` | P1 | **IMPL** | T: 15 Flutter tests. D: `heart_guard_web_system_status.png`. Served without CDN dependencies; a Chrome network log found no third-party requests (TDR-016, `ui_network_check.txt`). |
| FR-F13b | Native iOS build through Xcode | P1 attempt | **BLOCKED** | `heart_guard_ios_build_blocker.txt`. Needs `sudo xcodebuild -runFirstLaunch` and the iOS platform download (USER ACTION). |

### G. Backend infrastructure (RO5; supports all)

| ID | Requirement | Design reference | Phase | Status | Verification and evidence |
|---|---|---|---|---|---|
| FR-G01 | JWT authentication | flask-jwt-extended, structured error callbacks, PBKDF2 hashing | P2, P6 | **IMPL** | T: login validation, refresh rotation, old-refresh rejection, logout revocation; hashes never plaintext. |
| FR-G02 | Role-based access control | Roles `admin`, `clinician`, `patient` | P2, P6 | **IMPL** | T: patient isolation (403 `FORBIDDEN`); patient blocked from devices/patient creation and HTTP telemetry mirror. |
| FR-G03 | Patient management API | C1 | P6 | **IMPL** | T: `GET/POST/PATCH /api/v1/patients`, `/patients/<id>/summary`. |
| FR-G04 | Device management API | C2 | P6 | **IMPL** | T: `GET/POST /api/v1/devices`, duplicate 409, `/devices/<id>/assign`. |
| FR-G05 | Telemetry ingestion (MQTT → backend) | C3, C4, TDR-007 | P1 broker, P6 subscriber | **IMPL** | T/D: dedicated subscriber persists one row from two QoS 1 messages; HTTP telemetry mirror; registered/assigned-device checks. |
| FR-G06 | Physiological data storage | Separate ECG and vitals tables | P6 | **IMPL** | T: `ECGRecording`, `TelemetryReading`, FK integrity, idempotent telemetry, data_origin/delivery_mode provenance. |
| FR-G07 | ML inference | C7 | P6 | **IMPL** (fast profile) | T/E: raw mV replay and precomputed features via pinned `Phase4InferenceService`; exact score assertions; preprocessing/feature/inference latencies measured. |
| FR-G08 | XAI generation | C8, C9 | P5, P6 | **IMPL** (fast profile) | T/E: SHAP/LIME endpoints from real predictions; `shap_api_ms` measured; explicit failure status. |
| FR-G09 | Alert management | C10 | P6, P8 | PARTIAL | T/D: list/acknowledge implemented; P8 persistence service and versioned engine record `created → acknowledged → resolved_manually`. No auto-recovery claim; full clinical lifecycle UI planned. |
| FR-G10 | Symptom reporting API | C11 | P6 | **IMPL** | T: `GET/POST /patients/<id>/symptoms`. |
| FR-G11 | Weight recording API | C12 | P6 | **IMPL** | T: `GET/POST /patients/<id>/weights`. |
| FR-G12 | Audit logging | Security §4.2 | P2, P6 | PARTIAL | T: access/login audit persistence; immutable event stream planned. |
| FR-G13 | Structured error handling | TDR-005 | P1 | **IMPL** | T: `test_errors.py` (9 tests) plus Phase 6 error-code assertions. |
| FR-G14 | API documentation | [API data contracts](../architecture/api-data-contracts.md), [Phase 6 architecture](../architecture/phase6-backend-integration.md) | P1+, P6 | PARTIAL | I: health and Phase 6 endpoint contracts documented; full C1–C12 OpenAPI still planned. |
| FR-G15 | Health endpoint `GET /api/v1/health` | Contracts §4 | P1, P6 | **IMPL** | T: `test_health.py` (11 tests). D: live `curl` in [`phase6/health_check.json`](../evidence/phase6/health_check.json) with `frozen_models` check. |
| FR-G16 | Structured data validation | Pydantic models with `ConfigDict(extra="forbid")` | P1+, P6 | **IMPL** | T: telemetry/login/ECG schemas; malformed and extra-field payloads 422; telemetry missing-value policy tested. |
| FR-G17 | SQLite via SQLAlchemy | TDR-006 | P1, P6 | **IMPL** | T: ≥14 domain tables created, `PRAGMA foreign_key_check` clean, invalid FK insert rejected; tolerant `init_db()` for health reporting. |

## 2. Dataset and scientific requirements (brief §4)

| ID | Requirement | Status | Verification and evidence |
|---|---|---|---|
| DR-01 | PTB-XL 1.0.3 from the official source | **IMPL** | Provenance: official source `physionet.org/files/ptb-xl/1.0.3/`, served by the PhysioNet AWS Open Data mirror |
| DR-02 | Metadata and 100 Hz records first, no unnecessary 500 Hz download | **IMPL** | 7 metadata files plus 43,598 record files. `records500` not downloaded (TDR-011). |
| DR-03 | Additional datasets (MIT-BIH, Cleveland) only in separate, justified experiments | POLICY | Contracts §1.5. None used yet. |
| DR-04 | No assumed access to NHK data and no fabricated local records | POLICY | No NHK data present (security §2) |
| DR-05 | Patient-level separation | **IMPL** (verified) | 18,869 patients, 0 spanning folds |
| DR-06 | Recommended stratified folds | PARTIAL | Recorded in provenance (`recommended_split`). Applied in P2. |
| DR-07 | Prevent data leakage | SPEC | Data flow R2 (leakage-safe pipeline). Leakage tests planned. |
| DR-08 | Preprocessing fitted on training data only | SPEC | R2 (`Pipeline` fitted per training fold) |
| DR-09 | Oversampling only within training partitions | SPEC | R2 (`imblearn` pipeline) |
| DR-10 | Preserve dataset provenance | **IMPL** | `ptbxl_provenance.json` (3 runs), checksums, citations |
| DR-11 | Reproducible random seeds | PARTIAL | `GLOBAL_RANDOM_SEED = 42`, used in the smoke test. Manifests planned for P2. |
| DR-12 | Distinguish real, recorded, simulated and physical-sensor data | SPEC | TDR-014 (`data_origin` × `delivery_mode`) |
| DR-13 | Never combine unrelated datasets as synchronised patient records | POLICY | Contracts §1.5 |
| DR-14 | Address 12-lead clinical ECG vs single-lead wearable ECG | SPEC | [Research limitations](research-limitations.md), TDR-012 |
| DR-15 | Scientifically justified single-lead pathway | SPEC (proposed) | Data flow R3, TDR-012. Confirmed on fold 9 in P2. |
| DR-16 | MI classification never represented as validated prediction of post-discharge ACS deterioration | POLICY | TDR-013. Disclaimers in contracts C7–C10. |

## 3. Non-functional requirements (brief §6)

| ID | Requirement | Status | Verification and evidence |
|---|---|---|---|
| NFR-01 | Clean, modular architecture | **IMPL** (P1 scope) | Flask app factory, routes, services and schemas layers. Laravel service client. Flutter models, services, state and screens. |
| NFR-02 | Maintainable code and consistent naming | **IMPL** | ruff check and format, Laravel Pint, `flutter analyze`. All pass in `scripts/run_tests.sh`. |
| NFR-03 | Secure configuration | **IMPL** (P1 scope) | Security §4.1, `network_exposure.txt`, 10 configuration tests |
| NFR-04 | Automated testing | **IMPL** | `scripts/run_tests.sh`: all suites pass ([Phase 1](../testing/phase1-testing-report.md) and [Phase 2–3](../testing/phase2-phase3-testing-report.md) reports). |
| NFR-05 | Reproducible research | PARTIAL | [Reproducibility](../architecture/reproducibility.md). P2–3 pipeline config is hashed and versioned; hashed model-experiment manifests are Phase 4. |
| NFR-06 | Robust error handling | **IMPL** (P1 scope) | Error envelope tests. Unreachable-backend handling in both UIs (tests). |
| NFR-07 | Professional documentation | **IMPL** (P1 scope) | `documentation/` (index in `documentation/README.md`) |
| NFR-08 | Privacy and pseudonymisation | SPEC | TDR-015, security §5 |
| NFR-09 | Performance: latency is measured, not assumed | PARTIAL | Health-check latencies reported live. Inference and XAI latency planned (P2–P4). |
| NFR-10 | Academic integrity: no fabricated or placeholder results | POLICY | Testing report records only executed results. `results/metrics/` and `results/figures/` contain descriptive dataset/QA outputs only; no model performance is reported before Phase 4. |

## 4. Phase 1 tasks (brief §5)

| Task | Description | Status | Evidence |
|---|---|---|---|
| T1 | Inspect the development environment | **IMPL** | [environment_report.md](../evidence/phase1/environment_report.md) |
| T2 | Create the project structure and root files | **IMPL** | Repository tree, `README.md` |
| T3 | Python 3.11 virtual environment and ML/XAI stack | **IMPL** | `python_env_verification.json` (27/27 imports, 6/6 smoke checks, `pip check`: "No broken requirements found."), `requirements-lock.txt` |
| T4 | Cardio Track Laravel application on :8000 with Chart.js | **IMPL** | `cardio_track_system_status.png`, 4 PHPUnit feature tests (plus the unmodified Laravel scaffold example test) |
| T5 | Heart Guard Flutter app: iOS attempt, Web fallback on :3000 | **IMPL** (Web) / **BLOCKED** (iOS) | `heart_guard_web_system_status.png`, `flutter_doctor.txt`, `heart_guard_ios_build_blocker.txt` |
| T6 | Flask backend on :5001 with `/api/v1/health` and tests | **IMPL** | 57 pytest tests (11 health), `pytest_results.txt` |
| T7 | Mosquitto on :1883 with a pub/sub test and topic conventions | **IMPL** | `mqtt_pubsub_result.json`, [MQTT conventions](../architecture/mqtt-topic-conventions.md) |
| T8 | PTB-XL acquisition (metadata and 100 Hz), resumable | **IMPL** (complete) | `ptbxl_verify_records100.txt` |
| T9 | Shared data contracts | **IMPL** (documented) | [API data contracts](../architecture/api-data-contracts.md) (C1–C12) |
| T10 | Git configuration, `.gitignore`, initial commit (no push) | **IMPL** | Testing report §Git |
| T11 | Development automation scripts and VS Code tasks | **IMPL** | `scripts/`, `.vscode/tasks.json` |
| T12 | Academic documentation | **IMPL** | `documentation/README.md` index |

## 5. Phase 2–3 tasks (recovery verification, 18 December 2026)

| Task | Deliverable | Status | Evidence |
|---|---|---|---|
| P2-T1 | PTB-XL validation and descriptive EDA | **IMPL** | `results/metrics/phase2_dataset_summary.json`, `results/figures/phase2/` |
| P2-T2 | MI label engineering, exclusions and cohorts | **IMPL** | `datasets/processed/ptbxl/v1/labels/`, `label_mapping_report.md` |
| P2-T3 | Patient-level partitions and grouped CV keys | **IMPL** | `splits/split_manifest.parquet`, 0 patient overlap |
| P2-T4 | Filtering, signal quality, R-peaks and delineation | **IMPL** | `quality/`, `results/metrics/{signal_quality_summary,delineation_validation_summary}.json` |
| P3-T1 | Pathway A (397 features) and Pathway B (45 features) | **IMPL** | `ml_ready/`, `results/metrics/phase3_feature_summary.json` |
| P3-T2 | Feature QA, leakage and missingness reports | **IMPL** | `reports/feature_validation_report.json`, `reports/missingness_train_pathway_*.csv` |
| P3-T3 | Figures, research summary and documentation v1.1 | **IMPL** | `results/figures/phase3/`, `results/phase2_phase3_research_summary.md`, [limitations v1.1](research-limitations.md) |
| P3-T4 | Regression tests and coverage accounting | **IMPL** | [Phase 2–3 testing report](../testing/phase2-phase3-testing-report.md), [handover audit](../evidence/opencode-handover-audit.md) |
| P4-T1 | Model training, evaluation, XAI and alerts | PARTIAL | Fast-profile training/evaluation complete; SHAP/LIME execution and alert integration pending (XAI executed in P5, backend in P6). |

## 6. Phase 4–5 execution tasks (19 December 2026)

| Task | Deliverable | Status | Evidence |
|---|---|---|---|
| P4-T2 | Frozen `phase4-fast-20261218` manifest, checksums and sealed fold-10 evaluation | **IMPL** | `results/metrics/phase4/experiment_manifest.json`, `experiment_manifest.sha256` (`687e65014f60a30648333d18ebd6e9f488770ca091939a025d5da5ac552a788e`), `heldout_test_results.csv` |
| P4-T3 | Two pinned models (A 397 / B 45 features) with frozen thresholds | **IMPL** | `backend/services/model_registry.py` allow-list, `results/metrics/phase4/selected_thresholds.json` |
| P5-T1 | Fast-profile SHAP/LIME for frozen selected models, no retraining | **IMPL** | `results/metrics/phase5/`, `results/figures/phase5/`, `documentation/evidence/phase5-research-results.md` |
| P5-T2 | Cached explanation service with artifact-keyed cache and safety wording | **IMPL** | `ml_engine/explainability/service.py`, `tests/ml_engine/test_phase5_explainability.py` |

## 7. Phase 6 backend integration tasks (19 December 2026)

| Task | Deliverable | Status | Evidence |
|---|---|---|---|
| P6-T1 | Explicit pathway/model registry with checksum verification and exact schema validation | **IMPL** | `backend/services/model_registry.py`, `model_runtime.py`; `test_manifest_checksum_and_explicit_model_registry`, `test_exact_feature_schema_validation_and_wrong_pathway` |
| P6-T2 | JWT auth, RBAC, patient isolation and patient/device APIs | **IMPL** | `backend/routes/{auth,patients,devices}.py`; three Phase 6 tests |
| P6-T3 | C4 telemetry validation, registered/assigned-device checks, idempotence, null/zero preservation | **IMPL** | `backend/schemas/telemetry.py`, `services/telemetry.py`; `test_telemetry_validation_missing_values_and_dedupe`, `test_telemetry_rejects_unassigned_device_and_patient_http_mirror` |
| P6-T4 | Dedicated MQTT subscriber with bounded queue, safe sessions, reconnection and graceful shutdown | **IMPL** | `backend/mqtt_ingest.py`; `test_mqtt_ingestion_via_broker`; 10/10 loopback pub-sub |
| P6-T5 | Raw PTB-XL mV replay through frozen Phase 3 pipeline and pinned inference; separate precomputed-feature pathway | **IMPL** | `backend/services/ecg.py`; `test_raw_ptbxl_replay_inference_persistence_and_explanations`; demo evidence |
| P6-T6 | SHAP (primary)/LIME (secondary) endpoints with patient-level access on cache hits | **IMPL** | `backend/routes/predictions.py`; explanation tests; `phase6_demo.txt` |
| P6-T7 | Clinical workflows (alerts, symptoms, weights, dashboard) and health with non-critical `frozen_models` | **IMPL** | `backend/routes/{clinical,health}.py`; `test_clinical_workflows_and_dashboard`; `health_check.json` |
| P6-T8 | Deterministic demo and full verification evidence | **IMPL** | `scripts/demo_phase6.py` (`PHASE 6 DEMO PASSED`), `documentation/evidence/phase6/`, [Phase 6 testing report](../testing/phase6-testing-report.md) (280 tests, 58%, PHPUnit 5/19, Flutter 15) |
| P6-T9 | Async explanation jobs, Flask-Migrate, Redis/Celery, expanded admin tooling, performance work | PLANNED | Deferred; see [Phase 6 architecture](../architecture/phase6-backend-integration.md) |

## 8. Phase 7–8 tasks and evidence (19 December 2026)

| Task | Deliverable | Status | Verification and evidence |
|---|---|---|---|
| P7-T1 | Python wearable simulator with scenarios A–E, explicit `data_origin`/`delivery_mode` ; no synthetic ECG waveform (ECG topic carries only public PTB-XL mV replay) | **IMPL** | `wearable/simulator/`; 6 focused Phase 7 tests; `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl` |
| P7-T2 | QoS 1 paho MQTT publication to local broker, C4 identity/dedupe and null/zero preservation | **IMPL** | `tests/wearable/test_phase7.py`; local broker round-trip; evidence JSONL |
| P7-T3 | Public PTB-XL `ecg_id=3` calibrated mV replay (1000x12/100 Hz/Lead II), backfill 3 deduped rows | **IMPL** | `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl`; demo transcript |
| P7-T4 | Modular ESP32 firmware source (multi-sensor + PubSubClient QoS 0) | **PARTIAL** | `wearable/firmware/src/` source inspection only; compile/upload/hardware **not executed**; no PlatformIO/Arduino CLI, no confirmed board (L-45, U4/U7) |
| P7-T5 | Firmware bench verification, forced Wi-Fi outage, SD-card buffering and ADC mV calibration | **BLOCKED** | Toolchain/board absent; bench-only policy (L-14/L-34/L-45) |
| P8-T1 | Versioned `cardiomon-contextual-research@1.0.0` pure, transparent policy engine | **IMPL** | `tests/backend/test_phase8.py` (8 passed); policy code inspection; no inference in MQTT callbacks/worker |
| P8-T2 | Contextual persistence service and contextual routes | **IMPL** | `tests/backend/test_phase8.py`; `demo_transcript.txt` alert transitions `['created','acknowledged','resolved_manually']` |
| P8-T3 | Explicit stored-ECG inference route with MQTT ECG metadata preservation | **IMPL** | `tests/backend/test_phase8.py`; demo replay scores and preserved metadata; raw ADC remains non-inference input |
| P8-T4 | Safety boundaries: poor ECG quality insufficient/no inference, missing physiology separate finding, cooldown update and manual resolution | **IMPL** (software) | Phase 8 focused tests; demo `ECG_SIGNAL_INSUFFICIENT`, `PHYSIOLOGICAL_DATA_MISSING`, `SENSOR_DISCONNECTED`; no combined probability, diagnosis, emergency triage or recovery claim |
| P8-T5 | Frozen-model contract preservation | **IMPL** | `B_single_lead__random_forest__v1` threshold `0.15085023184503468`; `A_multilead__xgboost__v1` unchanged; no retraining/redownload/feature re-run |
| P8-T6 | End-to-end demonstration and regression evidence | **IMPL** | `documentation/evidence/phase7_phase8/demo_transcript.txt`, `demo_latency.json`, `sim_a_evidence.jsonl`, `run_tests_summary.txt`; `./scripts/run_tests.sh` 11/11, 295 pytest in 34.20s (59% branch), PHPUnit 5/19, Flutter 16, MQTT 10/10 |
| P8-T7 | Robust latency/load benchmark and clinical validation | **PLANNED** | Single n=1 `demo_latency.json`; no clinical data/approved study (L-46/L-48) |

## 9. Phases 9–14: client applications and UI/UX redesign (19–20 December 2026)

This section **supersedes the Status column of §1 E (FR-E01–E24) and F (FR-F01–F13)**. Those rows still show the
Phase 8 state. Evidence types: T = automated test, D = demonstration or screenshot, I = inspection.

### 9.1 Cardio Track (FR-E)

| ID | Status | Verification and evidence |
|---|---|---|
| FR-E01 Clinician authentication | **IMPL** | T: `ClinicianDashboardTest` (protected-route redirect, server-side token storage, invalid credentials, patient accounts rejected, single token refresh). D: keyboard-only login (Phase 14 accessibility check) |
| FR-E02 Professional dashboard | **IMPL** | D: Phase 14 review queue and KPI tiles; [design rationale](../design/phase14-ui-ux-design-rationale.md). T: `test_overview_review_queue_lists_high_priority_patients_first` |
| FR-E03 / E04 Registration and management | **IMPL** | Create, edit and update routes against `/api/v1/patients`. D: Phase 13 and 14 screenshots |
| FR-E05 Search and filtering | **IMPL** | Search by name or patient code; Needs-review filter. T: `test_patient_list_review_filter_hides_patients_without_review_items` |
| FR-E06 Patient profiles | **IMPL** | D: `after/cardio-track/*/04-patient-detail*.png`. T: missing-readings / no-model-result test |
| FR-E07 ECG waveform | **IMPL** | Real PTB-XL replay samples from the recording endpoint (no synthetic waveform). D: patient page and scenarios |
| FR-E08 – E11 Vital-sign monitoring | **IMPL** | Authenticated polling; missing values shown as Unavailable, not 0. D: scenario screenshots |
| FR-E12 Historical charts | **IMPL** | Chart.js history charts with `aria-label` (Phase 14 check) |
| FR-E13 Experimental classification | **IMPL** | Frozen model, score, threshold 0.15085023184503468, result, provenance; labelled experimental, not a diagnosis. D: `stable` 0.1391 below, `elevated` 0.2747 above |
| FR-E14 Alert management | **IMPL** | Acknowledge, manual ECG resolution with required note, audit trail. T: resolution-notes tests. D: `05-alerts.png` |
| FR-E15 / E16 SHAP and LIME views | **IMPL** | Plain-language top factors plus disclosures for SHAP chart, LIME and metadata. T: LIME condition test |
| FR-E17 Device management | **IMPL** | Device list, assignment, connectivity, battery, heartbeat, provenance |
| FR-E18 / E19 Symptoms and weights | **IMPL** | Patient page records tabs; Heart Guard submissions visible to clinicians (Phase 11 workflow) |
| FR-E20 Reports and exports | **PLANNED** | No export feature implemented |
| FR-E21 User management | **PLANNED** | Accounts are seeded; no user-management UI |
| FR-E22 Audit log view | **PARTIAL** | Per-alert audit trail with actor and time; no system-wide audit-log page |
| FR-E23 Responsive layouts | **IMPL** | D: 1440 px and 834 px captures (Phase 14) |
| FR-E24 Real backend data only | **IMPL** | No mock APIs; all values from Flask |

### 9.2 Heart Guard (FR-F)

| ID | Status | Verification and evidence |
|---|---|---|
| FR-F01 Patient authentication | **IMPL** | T: invalid credentials and clinician accounts rejected; one refresh on concurrent 401s; expiry clears session. Limitation: sign-out on browser refresh (token held in memory only) |
| FR-F02 Patient profile | **IMPL** | "Me" tab. D: `after/heart-guard/*/07-me*.png` |
| FR-F03 / F04 Wearable association and connectivity | **IMPL** | Wearable card; inactive device shown as not connected. T: disconnected-device test. D: disconnect scenario |
| FR-F05 Physiological monitoring | **IMPL** | Large reading cards with time; stale and unavailable states. T: readings, missing and stale tests |
| FR-F06 Historical readings | **IMPL** | Trends tab charts with gaps for missing values; weight chart. T: axis-scale tests |
| FR-F07 Notifications | **IMPL** | Updates tab, plain-language headlines, read/unread. T: mark-read test; headline mapping test |
| FR-F08 Symptom reporting | **IMPL** | Separate form, severity, notes, confirmation, history. T: submission test |
| FR-F09 Weight recording | **IMPL** | Separate form with backend-range validation. T: submission and validation tests |
| FR-F10 Patient-friendly explanations | **IMPL** (by design: no scores) | Phase 14 removed model names, scores, thresholds and SHAP values from patient views. T: assertions that none appear on Home |
| FR-F11 Privacy and consent information | **PARTIAL** | Research and data notice on the Me tab; no in-app consent capture |
| FR-F12 Settings | **PLANNED** | Not implemented |
| FR-F13a Flutter Web | **IMPL** | 30 Flutter tests; release web build served on :3000 |
| FR-F13b Native iOS | **NOT VERIFIED** | Not built or tested |

### 9.3 Phase 14 tasks

| Task | Deliverable | Status | Evidence |
|---|---|---|---|
| P14-T1 | Checkpoint before redesign | **IMPL** | Tag `phase13-pre-phase14-checkpoint` |
| P14-T2 | Problem analysis and design rationale | **IMPL** | [Design rationale](../design/phase14-ui-ux-design-rationale.md) |
| P14-T3 | Cardio Track redesign | **IMPL** | Commit `f0ee8be`; 16 PHPUnit tests |
| P14-T4 | Heart Guard redesign for non-technical and older patients | **IMPL** | 30 Flutter tests; web build |
| P14-T5 | Scenario verification (stable, elevated, poor-signal, disconnect, restore) | **IMPL** | [Testing report](../testing/phase14-testing-report.md) §3; scenario screenshots |
| P14-T6 | Before/after screenshots | **IMPL** | `documentation/evidence/phase14/screenshots/`; [comparison](../design/phase14-before-after-comparison.md) |
| P14-T7 | Personas and journey maps (design assumptions) | **IMPL** | [Personas and journeys](../design/phase14-personas-and-journeys.md) |
| P14-T8 | Usability checklist | **IMPL** (developer self-check only) | [Checklist](../design/phase14-usability-evaluation-checklist.md); no participants |
| P14-T9 | Accessibility assessment | **IMPL** (self-assessment, not an audit) | [Assessment](../design/phase14-accessibility-assessment.md) |
| P14-T10 | Usability study with real users | **PLANNED** | Requires ethics approval |
