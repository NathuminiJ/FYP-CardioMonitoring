# Data Flow

| Item | Value |
|---|---|
| Document status | **v1.1, end of Phases 2–3 (18 December 2026).** Flows F0 and R1 (acquisition and verification) are **IMPLEMENTED**. R2 is **PARTLY IMPLEMENTED**: labels, cohorts and patient-level splits exist, and model training is Phase 4. R3 is **PARTLY IMPLEMENTED**: the single-lead feature pathway exists. Every other flow is a **PLANNED** design that the contracts in [api-data-contracts.md](api-data-contracts.md) make concrete. Phase numbers in the plans below follow the Phase 1 roadmap; the renumbering is explained in [PROJECT_STATUS.md](../../PROJECT_STATUS.md). |
| Related | [system-architecture.md](system-architecture.md) · [api-data-contracts.md](api-data-contracts.md) · [mqtt-topic-conventions.md](mqtt-topic-conventions.md) · [reproducibility.md](reproducibility.md) · [security-privacy-ethics.md](security-privacy-ethics.md) · [../requirements/research-limitations.md](../requirements/research-limitations.md) |

The system has two families of data flow:

* **Operational flows (F)** run while patients are monitored: device → broker → backend → database → user interfaces.
* **Research flows (R)** run offline: public dataset → preprocessing → model training and evaluation → versioned artefacts used by the operational flows.

They meet in exactly one place. The operational ML inference step (F3) loads a model artefact produced by R2, identified by its SHA-256 hash. No patient data from the operational system flows back into model training in this project.

| ID | Flow | Status |
|---|---|---|
| F0 | System health check (dashboard and app → backend → database and broker) | **IMPLEMENTED** |
| F1 | ECG waveform stream | PLANNED (Phase 2 simulator, Phase 3 ESP32) |
| F2 | Physiological telemetry (vitals) stream | PLANNED (Phase 2–3) |
| F3 | Windowing, inference and explanation | PLANNED (Phase 2–3) |
| F4 | Early warning, alert lifecycle and audit | PLANNED (Phase 3) |
| F5 | Device connectivity, offline buffering and backfill | PLANNED (Phase 3) |
| F6 | Patient-reported data (symptoms, weight) | PLANNED (Phase 3) |
| R1 | PTB-XL acquisition, verification and provenance | **IMPLEMENTED** |
| R2 | Leakage-safe model development and evaluation | **PARTLY IMPLEMENTED**: labels, cohorts and splits (Phases 2–3); training and evaluation PLANNED (Phase 4) |
| R3 | Single-lead pathway and domain-shift assessment | **PARTLY IMPLEMENTED**: Pathway B features (Phases 2–3); device-side processing and domain-shift assessment PLANNED |

---

## F0. System health check (IMPLEMENTED)

This is the only operational flow that runs in Phase 1. It proves the integration path that every later flow reuses: the UI calls the backend, and the backend queries its dependencies.

```mermaid
sequenceDiagram
    autonumber
    participant BR as Clinician browser
    participant CT as Cardio Track :8000
    participant HG as Heart Guard web :3000
    participant API as Flask backend :5001
    participant DB as SQLite
    participant MQ as Mosquitto :1883

    BR->>CT: GET /
    CT->>API: GET /api/v1/health (server-side, 3 s timeout)
    API->>DB: SELECT 1 (critical check)
    API->>MQ: TCP connect, 0.5 s timeout (non-critical check)
    API-->>CT: envelope with status, version, per-check latency, request_id
    CT-->>BR: HTML status page and Chart.js latency chart
    BR->>HG: load Flutter web app (local CanvasKit, no CDN)
    HG->>API: GET /api/v1/health with Origin http://localhost:3000
    API-->>HG: envelope, Access-Control-Allow-Origin echoed (allow-listed)
    HG-->>BR: status screen and fl_chart latency chart
```

| Step | Behaviour verified in Phase 1 |
|---|---|
| Status mapping | `healthy`: every enabled check is up. `degraded`: broker down, HTTP 200. `unhealthy`: database down, HTTP 503 `SERVICE_UNHEALTHY` with the report in `error.details`. Tests: `test_health_reports_healthy_with_version`, `test_health_degraded_when_mqtt_broker_unreachable`, `test_health_unhealthy_returns_503_when_database_unavailable` (`tests/backend/test_health.py`). |
| Backend unreachable or failing | Cardio Track renders an explicit "unreachable" or "unhealthy" state instead of values (`test_status_page_reports_unreachable_backend_without_failing`, `test_status_page_shows_unhealthy_report_from_503_error_envelope`). Heart Guard maps failures to `NETWORK_ERROR`/`TIMEOUT` and shows an error with a retry action (`health_api_test.dart`, `widget_test.dart`). Its `BackendHealthController` clears the previous report when a refresh fails, so stale health is never shown as current (`backend_health_controller_test.dart`; this test fails if the clearing line is removed). |
| CORS | Allow-listed origins (`127.0.0.1`/`localhost` on ports 8000 and 3000) receive `Access-Control-Allow-Origin`. Other origins do not. Requests without `Origin` receive no CORS headers. |
| Traceability | Each response's `meta.request_id` is shown in both UIs. During verification, successive page loads showed distinct IDs. |

## F1. ECG waveform stream (PLANNED)

```mermaid
flowchart LR
    S["AD8232 analogue ECG"] --> ADC["ESP32 ADC<br/>fs 250 Hz, 12-bit"]
    LO["LO+ / LO- lead-off pins"] --> PK
    ADC --> PK["1 s packet<br/>cardiomon.ecg.v1<br/>seq, boot_id, t0_ms, quality"]
    PK -- "QoS 0 live" --> T1["cardiomon/v1/devices/{device_id}/ecg"]
    PK -- "Wi-Fi down" --> SD[("SD card buffer")]
    SD -- "QoS 1 after reconnect" --> T2["cardiomon/v1/devices/{device_id}/backfill/ecg"]
    T1 --> ING["Backend ingestion<br/>schema + range validation<br/>de-duplicate on device_id, boot_id, stream, seq"]
    T2 --> ING
    ING --> RAW[("raw packets<br/>unchanged")]
    ING --> SEG[("ECG segments<br/>gap-aware timeline")]
    SEG --> WIN["10 s analysis windows<br/>to F3"]
```

* **Units:** raw ADC counts, treated as arbitrary units until bench calibration (contracts §1.3).
* **Time:** sample *i* is at `t0_ms + i·1000/fs_hz`. Gaps are detected from `seq` and timestamp continuity and are never interpolated for display.
* **Lead-off:** samples flagged `lead_off = true` are stored but excluded from heart-rate derivation and inference.
* **Rate separation:** the waveform never shares a topic, table or retention policy with vitals (TDR-007).

## F2. Physiological telemetry stream (PLANNED)

```mermaid
flowchart LR
    MAX["MAX30102 PPG"] --> PR["pulse_rate, spo2<br/>+ quality"]
    DS["DS18B20"] --> TMP["skin_temperature"]
    MPU["MPU6050"] --> ACT["activity class,<br/>movement index, posture"]
    ECGHR["ECG R-peaks (on device)"] --> HR["heart_rate"]
    PR --> V["5 s vitals message<br/>cardiomon.vitals.v1"]
    TMP --> V
    ACT --> V
    HR --> V
    V -- "QoS 1" --> T["cardiomon/v1/devices/{device_id}/vitals"]
    T --> ING["Backend ingestion<br/>plausibility ranges, missing_reason"]
    ING --> VM[("vitals measurements<br/>value or null + missing_reason")]
    VM --> EWS["Early-warning engine (F4)"]
    VM --> UI["Charts in Cardio Track<br/>and Heart Guard (gaps shown)"]
```

* Every measurement is an object `{value, unit, method, quality, missing_reason}`. A missing value is `null` with a reason and is **never** imputed for storage or display (contracts §1.4).
* `pulse_rate` (PPG) and `heart_rate` (ECG) are kept separate. Their disagreement is itself a signal-quality indicator.

## F3. Windowing, inference and explanation (PLANNED)

```mermaid
flowchart TB
    WIN["10 s ECG window<br/>from F1"] --> Q{"SQI class at least acceptable<br/>and completeness at least 0.95?"}
    Q -- "no" --> REJ["prediction status<br/>rejected_low_quality or insufficient_data<br/>no score"]
    Q -- "yes" --> PRE["Preprocess as in training<br/>band-pass 0.5-40 Hz (windowed zero-phase),<br/>resample to 100 Hz, calibrated mV (TDR-024)"]
    PRE --> FE["Feature extraction<br/>same code path as R2"]
    FE --> M["Load model artefact<br/>verify artifact_sha256"]
    M --> P["prediction C7<br/>experimental_score, decision_threshold,<br/>predicted_label, inference_latency_ms"]
    P --> SH["SHAP C8<br/>additivity check"]
    P --> LI["LIME C9<br/>seeded, num_samples recorded"]
    SH --> N["Clinician and patient narratives"]
    LI --> N
    P --> EW["Early-warning engine (F4)"]
    REJ --> EW
```

* The window, the model version, the threshold and the inference latency are stored with every prediction, so any result can be traced and reproduced.
* `experimental_score` is never relabelled as "risk" or "probability of deterioration" anywhere in the flow (TDR-013).
* Explanations are generated from the actual trained model and the actual input features of that prediction. An explanation cache entry is invalid if the model hash changes.

## F4. Early warning, alert lifecycle and audit (PLANNED)

```mermaid
flowchart LR
    IN1["Vitals + quality (F2)"] --> R["Rule evaluation<br/>persistence window,<br/>activity context,<br/>minimum SQI"]
    IN2["Prediction or rejection (F3)"] --> R
    IN3["Connectivity events (F5)"] --> R
    IN4["Symptoms, weight (F6)"] --> R
    R --> D{"Same type already<br/>open or acknowledged?"}
    D -- "yes" --> INC["occurrence_count + 1"]
    D -- "no" --> SUP{"Suppression rule?<br/>e.g. motion artefact,<br/>poor signal"}
    SUP -- "yes" --> SU["status suppressed<br/>reason recorded"]
    SUP -- "no" --> A["new alert, status open<br/>priority by rule, persistence, symptoms"]
    A --> CT["Cardio Track alert queue"]
    CT --> ACK["acknowledge<br/>clinician + note"]
    ACK --> RES["resolve<br/>outcome recorded"]
    A --> AU[("immutable audit events")]
    ACK --> AU
    RES --> AU
    SU --> AU
```

Alert states follow contract C10: `open → acknowledged → resolved`, `open → resolved`, `open → suppressed`. Invalid transitions return `409 CONFLICT`. The `resolution.outcome` values (`false_positive_artifact`, `false_positive_other`, `actioned`, …) are the data source for the false-positive evaluation in Phase 4.

## F5. Device connectivity, offline buffering and backfill (PLANNED)

```mermaid
stateDiagram-v2
    [*] --> never_seen: device registered
    never_seen --> online: status online and heartbeat
    online --> stale: no heartbeat for 60-150 s
    stale --> online: heartbeat received
    stale --> offline: no heartbeat over 150 s
    online --> offline: Last Will offline (ungraceful disconnect)
    offline --> online: reconnect, status online
    online --> online: heartbeat every 30 s
```

While Wi-Fi or the broker is unavailable, the firmware writes packets to the SD card. After reconnecting, it publishes them on the `backfill/*` topics at QoS 1, with the original timestamps and `delivery_mode = "backfill"`, interleaved with live data and rate-limited. The heartbeat's `sd_buffer.pending_records` lets the backend report `backfill_in_progress`. A prolonged `offline` state raises a `device_offline` technical alert (F4).

## F6. Patient-reported data (PLANNED)

Heart Guard submits symptom reports (C11) and weight recordings (C12) over REST with the patient's JWT. Cardio Track can enter them on a patient's behalf with `entered_by = clinician`. Both are stored with `data_origin = manual_entry`. Configured symptom codes create a `symptom_reported` alert. A rapid weight-gain rule (thresholds pending clinical review) may raise `weight_gain_rapid`. Heart Guard shows an emergency-care notice before and after a symptom submission.

---

## R1. PTB-XL acquisition, verification and provenance (IMPLEMENTED)

```mermaid
flowchart LR
    SRC["PhysioNet PTB-XL 1.0.3<br/>physionet.org/files/ptb-xl/1.0.3"] -- "HTTP 302" --> S3["AWS Open Data mirror<br/>physionet-open.s3.amazonaws.com"]
    S3 --> DL["ml_engine.data.ptbxl download<br/>resumable Range requests,<br/>.part files, retries with backoff"]
    DL --> SUM["SHA256SUMS.txt<br/>(published checksums)"]
    SUM --> VER["ml_engine.data.ptbxl verify<br/>SHA-256 of every file,<br/>record and fold integrity"]
    DL --> RAW[("datasets/raw/ptb-xl/1.0.3<br/>metadata + records100<br/>git-ignored")]
    VER --> REP["datasets/metadata/<br/>ptbxl_verification_report.json"]
    DL --> PROV["datasets/metadata/<br/>ptbxl_provenance.json<br/>append-only runs[]"]
```

Verified results (`scripts/verify_ptbxl.sh`, full SHA-256 mode, 18 December 2026):

| Check | Result |
|---|---|
| Files present | 43,605 / 43,605 (7 metadata files and 43,598 `records100` `.hea`/`.dat` files) |
| Checksum mismatches | 0 |
| Records / unique `ecg_id` | 21,799 / 21,799 (0 duplicates) |
| Patients | 18,869 |
| Patients appearing in more than one `strat_fold` | **0** (patient-level separation holds) |
| SCP statements | 71 |
| Records per fold (1 → 10) | 2175, 2181, 2192, 2174, 2174, 2173, 2176, 2173, 2183, 2198 |

The 500 Hz recordings (`records500`) were deliberately **not** downloaded (TDR-011).

## R2. Leakage-safe model development and evaluation (PARTLY IMPLEMENTED)

> **Status after Phases 2–3.** The label definition, the cohorts and the fold-based partitions are implemented and tested (see [dataset-selection-and-justification.md](../requirements/dataset-selection-and-justification.md)). The primary target is MI against all eligible non-MI records, not MI against NORM. MI against NORM is kept as a separate sensitivity cohort. Model training, threshold selection and fold-10 evaluation remain Phase 4 work. The diagram below is the original Phase 1 plan.

The PTB-XL authors recommend folds 1–8 for training, fold 9 for validation and fold 10 for testing. Folds 9 and 10 contain only human-validated labels, and the folds are assigned per patient. The plan below keeps every fitted transformation inside the training data.

```mermaid
flowchart TB
    META["ptbxl_database.csv + scp_statements.csv"] --> LAB["Label definition fixed before training<br/>e.g. diagnostic superclass MI vs NORM,<br/>likelihood threshold documented"]
    LAB --> SPLIT{"strat_fold"}
    SPLIT -- "1-8" --> TRN["Training folds"]
    SPLIT -- "9" --> VAL["Validation fold"]
    SPLIT -- "10" --> TST["Test fold<br/>touched once, at the end"]

    subgraph CV["Inside the training folds only"]
        TRN --> LOFO["Cross-validation:<br/>leave-one-strat_fold-out over folds 1-8<br/>(patient-grouped by construction)"]
        LOFO --> PIPE["imblearn Pipeline per CV split:<br/>fit scaler/imputer and oversampler<br/>on the fitting part only"]
        PIPE --> HPO["Hyperparameter search<br/>fixed seed, logged search space"]
    end

    HPO --> FIT["Refit best configuration on folds 1-8"]
    FIT --> THR["Select decision threshold<br/>and calibration on fold 9"]
    THR --> FINAL["Freeze model, threshold, preprocessing"]
    FINAL --> TST
    TST --> MET["results/metrics, results/figures:<br/>accuracy, precision, recall, specificity,<br/>F1, ROC-AUC, PR-AUC, confusion matrix,<br/>inference latency, with CIs"]
    FINAL --> ART[("model artefact + SHA-256<br/>+ experiment config + lock file hash")]
```

Leakage controls (each one will be enforced in code and tested in Phase 2):

1. Splits use PTB-XL's `strat_fold`. Records are never shuffled into new random splits, so no patient crosses partitions (verified by R1).
2. Scalers, imputers, feature selectors and oversamplers (e.g. SMOTE) are fitted inside each training partition through an `imblearn` pipeline, never on validation or test data.
3. Hyperparameters, the decision threshold and calibration are chosen without fold 10.
4. Fold 10 is evaluated once per frozen model. Any later change creates a new model version, and the earlier result is kept and reported.
5. All randomness uses `GLOBAL_RANDOM_SEED` (default 42). Seeds are stored in each experiment record.

## R3. Single-lead pathway and domain-shift assessment (PARTLY IMPLEMENTED, Phases 2–3)

> **Status after Phases 2–3.** Pathway B (45 single-lead features) is implemented on PTB-XL lead II, provisionally (TDR-024). It keeps absolute mV features rather than amplitude normalisation, so 23 of its 45 features need a calibrated device gain. The windowed zero-phase device filtering and resampling to 100 Hz are designed but not implemented. See [feature engineering §9](feature-engineering.md#9-pathway-b-wearable-compatibility-and-domain-shift) and [ECG preprocessing §8](ecg-preprocessing-pipeline.md#8-offline-research-pipeline-versus-the-real-time-wearable-implementation). The text below is the original Phase 1 plan.

PTB-XL contains clinical 12-lead ECGs. The wearable acquires a single-lead ECG with an AD8232 front end. The planned pathway:

1. **Lead selection.** Train single-lead models on one PTB-XL lead chosen to resemble the wearable's electrode placement (candidate leads I and II, selected on the validation fold and justified in the report). Report a 12-lead reference model alongside it to quantify the information lost.
2. **Harmonised preprocessing.** The same band-pass filter, 100 Hz sampling, amplitude normalisation and interval-based features are applied to dataset and wearable signals, implemented once in `ml_engine/preprocessing` and `ml_engine/features`.
3. **Domain-shift assessment.** Compare feature distributions between PTB-XL test records, simulator output (`data_origin = simulated`) and bench recordings (`physical_sensor`, safe bench setup only). Any performance claim stays tied to PTB-XL. Wearable inference is reported as a feasibility demonstration, not as validated performance.

The scientific limits of this pathway are discussed in [research-limitations.md](../requirements/research-limitations.md).

---

## Data stores (planned logical model)

| Store | Content | Written by | Notes |
|---|---|---|---|
| `users`, `roles` | Clinician, administrator and patient accounts | Backend auth | Password hashes only |
| `patients` | Direct identifiers + pseudonymous `patient_id` | Cardio Track via API | Only table holding direct identifiers |
| `devices`, `device_assignments` | Device registry and assignment history | Cardio Track via API | Assignment periods attribute data to patients |
| `raw_packets` | Unmodified MQTT payloads | Ingestion | Audit and reprocessing |
| `ecg_segments` | Validated waveform segments | Ingestion | High volume, separate retention |
| `vitals_measurements` | Low-rate measurements with quality | Ingestion | |
| `device_status_events` | Status, heartbeat, LWT | Ingestion | |
| `predictions`, `explanations` | C7, C8, C9 | ML and XAI services | Reference the model artefact hash |
| `alerts`, `audit_events` | C10 and every state change | Early-warning engine, API | Audit is append-only |
| `symptom_reports`, `weight_records` | C11, C12 | API | `manual_entry` |

## Provenance and missing data along the flows

* `data_origin` is set **at the source**: firmware → `physical_sensor`, simulator → `simulated` or `public_dataset` + `source_ref`, UI entry → `manual_entry`. It is propagated unchanged to every derived object. A window mixing origins is rejected.
* `delivery_mode` (`live`, `backfill`, `replay`) records how data arrived. Both UIs badge anything that is not `physical_sensor` + `live`.
* Missing values remain `null` with `missing_reason` from device to chart. Inference requires minimum quality and completeness. Charts show gaps.
