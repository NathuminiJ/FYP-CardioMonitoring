# System Architecture

| Item | Value |
|---|---|
| Project | Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge Acute Coronary Syndrome (ACS) Patients Using Wearable Multi-Modal Physiological Data |
| Author | W.M. Nathumini Pramuditha Jayathilake (CB012526), BSc (Hons) Computer Science, University of Staffordshire / APIIT Sri Lanka |
| Document status | **v1.0, end of Phase 1 (18 December 2026).** Describes the target architecture and states, component by component, what is implemented and verified now and what is planned. |
| Related | [api-data-contracts.md](api-data-contracts.md) · [data-flow.md](data-flow.md) · [mqtt-topic-conventions.md](mqtt-topic-conventions.md) · [technical-decision-records.md](technical-decision-records.md) · [security-privacy-ethics.md](security-privacy-ethics.md) · [reproducibility.md](reproducibility.md) · [../requirements/requirements-traceability-matrix.md](../requirements/requirements-traceability-matrix.md) · [../requirements/research-limitations.md](../requirements/research-limitations.md) |

**Status labels used in every document**

| Label | Meaning |
|---|---|
| **IMPLEMENTED** | Code exists in the repository *and* was executed and verified in Phase 1. Evidence is in [`documentation/evidence/phase1/`](../evidence/phase1/) or [`documentation/testing/phase1-testing-report.md`](../testing/phase1-testing-report.md). |
| **PLANNED (Phase n)** | Designed and documented. No functional code yet. Directories or empty Python packages may exist as placeholders. |
| **BLOCKED** | Attempted in Phase 1 and prevented by an external dependency. The blocker is documented. |

---

## 1. Purpose and scope

The framework monitors post-discharge ACS patients remotely with a wearable, multi-modal sensor device. Physiological data flows to a backend, which:

1. stores it with full provenance;
2. runs experimental machine-learning classification on ECG windows;
3. explains every model output with SHAP and LIME;
4. passes the outputs to a contextual early-warning engine, which raises prioritised, auditable alerts for clinicians.

Clinicians use the **Cardio Track** web dashboard. Patients use the **Heart Guard** mobile app.

> **Research framing.** The ML component classifies ECG patterns (for example MI vs. normal) on the retrospective PTB-XL dataset. Its output is an **experimental classification score**. It is not a validated probability of future post-discharge deterioration, and the system is not a medical device. See [research-limitations.md](../requirements/research-limitations.md).

## 2. Research objectives and architectural mapping

> The objective wording below is a **working definition** derived from the Phase 1 brief (requirements A–G). Replace it with the exact wording of the approved project proposal. The mapping does not depend on the wording.

| ID | Research objective (working definition) | Main components | Phase 1 contribution (IMPLEMENTED) | Planned work |
|---|---|---|---|---|
| **RO1** | Design and build a wearable multi-modal monitoring prototype (ECG, heart rate, SpO₂, skin temperature, activity) with signal-quality assessment and reliable transmission (MQTT, Wi-Fi reconnection, offline SD buffering, recovery). | ESP32 firmware, wearable simulator, Mosquitto, ingestion service | Local broker on `127.0.0.1:1883`. Pub/sub verified (20/20 QoS 1 messages in order). Topic namespace, payload contracts C3–C6 and the authenticated TLS device configuration template, validated with `mosquitto --test-config`. | Simulator (Phase 2). Firmware, SD buffering, backfill and connectivity (Phase 3). |
| **RO2** | Develop and rigorously compare ML models (Logistic Regression, Random Forest, XGBoost, MLP) for ECG classification on PTB-XL with patient-level evaluation, including a scientifically justified single-lead pathway that matches the wearable. | `ml_engine/` | PTB-XL 1.0.3 metadata and all 21,799 100 Hz records downloaded with resumable transfer and SHA-256 verification. Provenance recorded. Patient-level fold integrity verified (0 patients span folds). Full ML stack importable (scikit-learn 1.9.1, XGBoost 3.2.0, imbalanced-learn 0.14.2, NeuroKit2 0.3.0). | Preprocessing, features, single-lead pathway, model training and evaluation (Phase 2). |
| **RO3** | Provide genuine, model-derived explanations (SHAP, LIME) at global and individual level for clinicians and patients, and evaluate explanation agreement, stability and latency. | `ml_engine/explainability/`, backend XAI service, UIs | SHAP 0.51.0 and LIME 0.2.0.1 installed and import-verified. Explanation contracts C8/C9 specified. | Explanation generation (Phase 3). Agreement, stability and latency evaluation (Phase 4). |
| **RO4** | Design a contextual early-warning engine that combines experimental scores, signal quality, activity context, persistence and missing-data handling, with prioritisation, false-positive suppression and an auditable alert lifecycle. | Backend early-warning service, alert store, Cardio Track | Alert contract C10 (states, de-duplication, audit fields), signal-quality contract C5 and missing-data rules (§1.4 of the contracts) specified. | Implementation (Phase 3). False-positive evaluation (Phase 4). |
| **RO5** | Deliver and evaluate an integrated platform (Flask backend, Cardio Track clinician dashboard, Heart Guard patient app) that is secure, privacy-preserving, usable and performant. | `backend/`, `cardio-track/`, `heart_guard/`, `infrastructure/` | Backend foundation with a health endpoint. Cardio Track and Heart Guard skeletons both display **live** backend health. Automation scripts and VS Code tasks. Unified test runner: 11/11 suites pass, covering 57 pytest, 5 PHPUnit (4 feature tests plus the unmodified Laravel scaffold example) and 15 Flutter tests, lint and static analysis, and 4 live integration probes (see the testing report). | Authentication and RBAC, patient and device management (Phase 2). Monitoring, alerts and XAI views (Phase 3). System evaluation (Phase 4). |

The detailed requirement-level mapping is in the [requirements traceability matrix](../requirements/requirements-traceability-matrix.md).

## 3. Architectural overview

The system is a small set of independently deployable components connected by two integration styles:

* **MQTT (publish/subscribe)** for device telemetry: high-frequency, unreliable links, offline buffering.
* **REST/JSON over HTTP** for every user-facing interaction.

The **Flask backend is the single system of record** (TDR-003). The dashboard and the app never talk to the broker or to each other directly.

```mermaid
flowchart LR
    classDef implemented fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
    classDef planned fill:#fafafa,stroke:#757575,stroke-width:1px,stroke-dasharray:5 5,color:#424242
    classDef blocked fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100

    subgraph Edge["Edge (patient)"]
        DEV["Wearable device<br/>ESP32 + AD8232, MAX30102,<br/>DS18B20, MPU6050, SD card"]:::planned
        SIM["Wearable simulator<br/>Python, NeuroKit2 / PTB-XL replay"]:::planned
        HG["Heart Guard<br/>Flutter patient app"]:::implemented
    end

    subgraph Server["Backend host"]
        MQ["Mosquitto broker<br/>MQTT 127.0.0.1:1883"]:::implemented
        API["Flask REST API<br/>/api/v1 on :5001"]:::implemented
        ING["Telemetry ingestion<br/>and validation"]:::planned
        ML["ML inference<br/>ml_engine models"]:::planned
        XAI["XAI engine<br/>SHAP and LIME"]:::planned
        EWS["Early-warning engine<br/>alerts and audit"]:::planned
        DB[("SQLite dev database<br/>SQLAlchemy")]:::implemented
    end

    subgraph Clinic["Clinician"]
        CT["Cardio Track<br/>Laravel + Blade + Chart.js :8000"]:::implemented
    end

    subgraph Research["Offline research pipeline"]
        DS[("PTB-XL 1.0.3<br/>records100 + metadata")]:::implemented
        TR["Training and evaluation<br/>LR, RF, XGBoost, MLP"]:::planned
        ART[("Versioned model<br/>artefacts + metrics")]:::planned
    end

    DEV -- "MQTT telemetry" --> MQ
    SIM -- "MQTT telemetry" --> MQ
    MQ -- "subscribe" --> ING
    ING --> DB
    ING --> ML
    ML --> XAI
    ML --> EWS
    XAI --> DB
    EWS --> DB
    API <--> DB
    CT -- "REST/JSON (server-side)" --> API
    HG -- "REST/JSON" --> API
    DS --> TR --> ART --> ML
```

*Solid green = IMPLEMENTED in Phase 1. Dashed grey = PLANNED. In Phase 1 the "Flask REST API" exposes only `GET /api/v1/health`, which probes the database and the broker. Both user interfaces display it live.*

## 4. Components

### 4.1 Component catalogue

| Component | Technology (installed version) | Directory | Responsibility | Phase 1 status | Evidence |
|---|---|---|---|---|---|
| Wearable device | ESP32, AD8232, MAX30102, DS18B20, MPU6050, SD module, battery, garment | `wearable/firmware/` | Acquisition, on-device signal quality, timestamping, MQTT publishing, Wi-Fi reconnection, SD buffering, backfill | **PLANNED (Phase 3).** Arduino IDE 2.3.11 / arduino-cli 1.6.0 present. ESP32 core not yet installed (deferred). | [environment_report.md](../evidence/phase1/environment_report.md) |
| Wearable simulator | Python 3.11, NeuroKit2, paho-mqtt | `wearable/simulator/` | Synthetic or replayed data for development and evaluation, always labelled `data_origin = simulated` or `public_dataset` | **PLANNED (Phase 2)** | — |
| MQTT broker | Eclipse Mosquitto 2.1.4 | `infrastructure/mqtt/` | Device-to-backend message transport, retained status and LWT | **IMPLEMENTED (local dev).** Loopback-only listener, persistence, test topic. Authenticated TLS template validated. | [mqtt_pubsub_result.json](../evidence/phase1/mqtt_pubsub_result.json) |
| Backend API | Python 3.11.18, Flask 3.1.3, Flask-SQLAlchemy 3.1.1 (SQLAlchemy 2.1.10), Flask-Migrate 4.1.0, Flask-JWT-Extended 4.7.4, Flask-CORS 6.0.5, Pydantic 2.14.4 | `backend/` | System of record, REST API, authentication and RBAC, ingestion, inference orchestration, alerts, audit | **IMPLEMENTED (foundation):** app factory, layered configuration, response envelope, structured errors, request IDs, security headers, CORS allow-list, JWT error handlers, `GET /api/v1/health`. **PLANNED:** all domain endpoints. | 57 pytest tests ([pytest_results.txt](../evidence/phase1/pytest_results.txt)) |
| Database | SQLite (development), via SQLAlchemy | `backend/instance/` (git-ignored) | Persistent storage | **IMPLEMENTED (connectivity only).** Health check executes `SELECT 1`. No domain tables yet. | Health endpoint `checks.database` |
| ML engine | NumPy 2.4.6, pandas 3.1.2, SciPy 1.17.1, scikit-learn 1.9.1, XGBoost 3.2.0, imbalanced-learn 0.14.2, wfdb 6.3.0, NeuroKit2 0.3.0 | `ml_engine/` | Dataset acquisition, preprocessing, features, training, evaluation, persistence | **IMPLEMENTED:** `ml_engine/data` (PTB-XL acquisition and verification). **PLANNED:** `preprocessing/`, `features/`, `models/`, `evaluation/` (empty packages). | [ptbxl_verify_records100.txt](../evidence/phase1/ptbxl_verify_records100.txt) |
| XAI engine | SHAP 0.51.0, LIME 0.2.0.1 | `ml_engine/explainability/` | Global and local explanations, narratives, agreement and stability | **PLANNED (Phase 3–4).** Libraries import-verified. | [python_env_verification.json](../evidence/phase1/python_env_verification.json) |
| Early-warning engine | Python service in the backend | `backend/services/` | Contextual rules, persistence, suppression, prioritisation, alert lifecycle | **PLANNED (Phase 3)** | Contract C10 |
| Cardio Track | PHP 8.6.1, Laravel 13.48.0, Blade, Chart.js 4.6.3, Tailwind CSS 4.3.5, Vite 8.4.4 | `cardio-track/` | Clinician dashboard (server-rendered client of the backend API) | **IMPLEMENTED (skeleton):** layout, `BackendApiClient`, system-status page with live backend health and a Chart.js latency chart. **PLANNED:** all clinical features. | 4 PHPUnit feature tests (+1 scaffold example); [screenshot](../evidence/phase1/cardio_track_system_status.png) |
| Heart Guard | Flutter 3.50.1, Dart 3.14.0, http 1.7.0, provider 6.1.6, fl_chart 1.3.2, intl 0.20.3 | `heart_guard/` | Patient app (iOS native, Flutter Web fallback) | **IMPLEMENTED (skeleton, web):** system-status screen with live backend health and an fl_chart latency chart. **BLOCKED (iOS simulator):** Xcode first-launch and the iOS platform need administrator rights. | 15 Flutter tests; [screenshot](../evidence/phase1/heart_guard_web_system_status.png); [iOS blocker](../evidence/phase1/heart_guard_ios_build_blocker.txt) |
| Automation | Bash 3.2-compatible scripts, VS Code tasks | `scripts/`, `.vscode/` | Environment verification, installation, dataset, start/stop/status, tests | **IMPLEMENTED** | [run_tests_output.txt](../evidence/phase1/run_tests_output.txt) |

### 4.2 Why three applications instead of one

* **Cardio Track (Laravel)** and **Heart Guard (Flutter)** are mandated by the project brief. They serve different users with different trust levels and devices.
* Business rules, validation, ML inference and the audit trail live **only in the backend**. Neither UI duplicates them. Cardio Track's own SQLite database holds only Laravel framework tables (sessions, cache, queue jobs; the skeleton `users` table is unused in Phase 1) and never physiological data (TDR-003).
* Cardio Track calls the API **server-side**. This is implemented for the health check through `BackendApiClient`. With the planned authentication (Phase 2), the clinician's browser therefore never holds a backend token. Heart Guard will call the API directly with a patient-scoped JWT (Phase 2).

## 5. Deployment view (local development, Phase 1)

Every service binds to the loopback interface only. Nothing is reachable from the local network. Phase 1 verified this for all four services. `lsof` shows ports 1883, 5001, 8000 and 3000 listening on `127.0.0.1` only, and `nc -z <LAN IP> <port>` was refused on each port ([`network_exposure.txt`](../evidence/phase1/network_exposure.txt)).

```mermaid
flowchart TB
    classDef svc fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef store fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c

    subgraph Mac["Developer Mac (Apple M2, macOS 26.6.1), loopback 127.0.0.1 only"]
        direction TB
        B["Flask backend<br/>python -m backend<br/>127.0.0.1:5001"]:::svc
        M["Mosquitto 2.1.4<br/>127.0.0.1:1883"]:::svc
        D["Cardio Track<br/>php artisan serve<br/>127.0.0.1:8000"]:::svc
        W["Heart Guard web build<br/>scripts/serve_static.py<br/>127.0.0.1:3000"]:::svc
        DB1[("backend/instance/<br/>cardiomonitoring_dev.db")]:::store
        DB2[("cardio-track/database/<br/>database.sqlite<br/>sessions, cache, jobs")]:::store
        DATA[("datasets/raw/ptb-xl/1.0.3<br/>536 MB, git-ignored")]:::store
    end
    BR["Browser"] --> D
    BR --> W
    W -. "fetch /api/v1/health (CORS allow-list)" .-> B
    D -- "HTTP, server-side" --> B
    B -- "SELECT 1" --> DB1
    B -- "TCP probe" --> M
    D --> DB2
```

| Service | Address | Start (background) | Stop | Health probe |
|---|---|---|---|---|
| MQTT broker | `127.0.0.1:1883` | `scripts/start_mqtt.sh --background` | `scripts/stop_all.sh mqtt` | TCP connect; `scripts/mqtt_pubsub_test.py` |
| Flask backend | `http://127.0.0.1:5001` | `scripts/start_backend.sh --background` | `scripts/stop_all.sh backend` | `GET /api/v1/health` |
| Cardio Track | `http://127.0.0.1:8000` | `scripts/start_dashboard.sh --background` | `scripts/stop_all.sh dashboard` | `GET /` |
| Heart Guard (web) | `http://localhost:3000` (bound to 127.0.0.1) | `scripts/start_heart_guard_web.sh --background` | `scripts/stop_all.sh heart_guard_web` | `GET /` and assets |
| All services | — | `scripts/start_all.sh` | `scripts/stop_all.sh` | `scripts/status.sh` |

The scripts keep PID files in `.run/` and logs in `logs/`, both git-ignored. Port 5001 is used because macOS reserves port 5000 for the AirPlay Receiver (TDR-008).

## 6. Backend internal architecture

The backend uses an **application factory** with explicit layers. Phase 1 implements the cross-cutting skeleton that every later endpoint reuses.

```mermaid
flowchart TB
    REQ["HTTP request"] --> HOOK["before_request<br/>assign X-Request-ID"]
    HOOK --> R["routes/ (blueprint api_v1, prefix /api/v1)<br/>HTTP concerns only"]
    R --> S["services/<br/>business logic (health_service)"]
    S --> SC["schemas/<br/>Pydantic models (envelope, health)"]
    S --> X["extensions<br/>SQLAlchemy, Migrate, JWT, CORS"]
    X --> DBL[("database/")]
    R --> RESP["responses.api_success / api_error<br/>uniform envelope"]
    ERR["errors.register_error_handlers<br/>APIError, ValidationError,<br/>HTTPException, Exception"] --> RESP
    RESP --> AFTER["after_request<br/>X-Request-ID + security headers"]
    CFG["config/settings.py<br/>development, testing, production<br/>secrets from environment"] -.-> X
```

| Concern | Phase 1 implementation (IMPLEMENTED) |
|---|---|
| Configuration | `backend/config/settings.py`. `development`, `testing` and `production` profiles, with `.env` loaded by python-dotenv. The `testing` profile is deterministic and ignores `.env`. Production refuses to start with a missing, placeholder or short (< minimum length) `SECRET_KEY`/`JWT_SECRET_KEY`, or with a wildcard CORS origin (`ConfigurationError`). Development substitutes an ephemeral random secret with a warning. `MAX_CONTENT_LENGTH` is 1 MiB. `PROPAGATE_EXCEPTIONS` is false. |
| Response envelope | `{success, data, error, meta:{request_id, timestamp, api_version}}` for every response ([contracts §3](api-data-contracts.md#3-api-response-structure-implemented)) |
| Errors | Mapped to stable `UPPER_SNAKE_CASE` codes (`RESOURCE_NOT_FOUND`, `METHOD_NOT_ALLOWED`, `VALIDATION_ERROR`, `INTERNAL_SERVER_ERROR`, …). Unhandled exceptions never leak stack traces or messages to clients. |
| Traceability | A client `X-Request-ID` is accepted only if it matches `^[A-Za-z0-9._-]{8,64}$`; otherwise a UUID4 hex ID is generated. The ID is echoed on every response and in the envelope `meta.request_id`. |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` |
| CORS | Explicit origin allow-list (`CORS_ALLOWED_ORIGINS`). No CORS headers on requests without `Origin` (TDR-010). |
| Authentication | Flask-JWT-Extended initialised with structured `401` handlers (`UNAUTHORIZED`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `FRESH_TOKEN_REQUIRED`). **No login endpoint yet (PLANNED, Phase 2).** |
| Health | `GET /api/v1/health`: `healthy` (all checks up), `degraded` (non-critical broker down, HTTP 200), `unhealthy` (critical database down, HTTP 503 `SERVICE_UNHEALTHY`) |
| Dev server | `backend/devserver.py` `LocalDevServer`. Skips a 35 s reverse-DNS lookup in the standard library server (TDR-009). |

## 7. Planned end-to-end runtime behaviour (Phases 2–3)

The sequence below is the **design target** that the contracts implement. None of it runs yet.

```mermaid
sequenceDiagram
    autonumber
    participant W as Wearable or simulator
    participant B as Mosquitto
    participant I as Ingestion service
    participant DB as Database
    participant ML as ML inference
    participant X as XAI engine
    participant E as Early-warning engine
    participant C as Cardio Track
    participant P as Heart Guard

    W->>B: ecg (QoS 0, 1 s packets) and vitals (QoS 1, every 5 s)
    B->>I: deliver to backend subscription
    I->>I: validate schema, plausibility, de-duplicate on seq
    I->>DB: store raw packet, measurements, provenance
    I->>ML: 10 s ECG window if quality and completeness are sufficient
    ML->>DB: prediction (experimental_score, threshold, model version, latency)
    ML->>X: request explanation for this prediction
    X->>DB: SHAP and LIME contributions and narratives
    ML->>E: prediction and context
    I->>E: vitals, signal quality, activity context
    E->>E: persistence, suppression, prioritisation
    E->>DB: alert and audit event
    C->>DB: clinician views via REST API (role clinician)
    C->>E: acknowledge or resolve alert via REST API
    P->>DB: patient views own data via REST API (role patient)
```

Design rules that the sequence relies on (all from the [contracts](api-data-contracts.md)):

* Inference runs only on windows whose signal quality and completeness meet documented minimums. Otherwise the prediction is stored as `insufficient_data` or `rejected_low_quality`, with no score (contracts §1.4, C7).
* Every explanation references the prediction and the exact model artefact hash it explains (C8/C9).
* Alert thresholds are configurable research parameters stored with each alert, pending clinical-supervisor review (C10).
* Simulated and replayed data keep their provenance end to end and are visibly badged in both UIs (contracts §1.5).

## 8. Cross-cutting concerns

| Concern | Approach | Detail |
|---|---|---|
| Security and privacy | Loopback-only development services, secrets in git-ignored `.env` files (mode 0600), pseudonymous identifiers, no identifiers over MQTT, role-based access (planned), audit trail (planned) | [security-privacy-ethics.md](security-privacy-ethics.md) |
| Provenance | `data_origin` × `delivery_mode` on every measurement, prediction and explanation | [contracts §1.5](api-data-contracts.md#15-data-provenance), TDR-014 |
| Reproducibility | Pinned lock file, fixed seeds, checksum-verified dataset, recommended PTB-XL folds, append-only provenance log | [reproducibility.md](reproducibility.md) |
| Observability | Request IDs across API and dashboard, per-service logs in `logs/`, health endpoint with per-dependency latency | §6 |
| Testing | pytest (backend, ML data layer, MQTT), PHPUnit (Cardio Track), Flutter tests (Heart Guard), integration probes in `scripts/run_tests.sh` | [phase1-testing-report.md](../testing/phase1-testing-report.md) |
| Limitations | 12-lead vs. single-lead ECG, retrospective labels, non-clinical sensors, pending local data | [research-limitations.md](../requirements/research-limitations.md) |

## 9. Phase roadmap

Phase assignments follow the contract headings in [api-data-contracts.md](api-data-contracts.md).

| Phase | Scope | State |
|---|---|---|
| **1. Foundation** | Environment, structure, Python stack, skeleton apps, backend health, MQTT, dataset acquisition, contracts, automation, documentation | **Complete** (blockers in [PROJECT_STATUS.md](../../PROJECT_STATUS.md)) |
| **2. Data and models** | PTB-XL preprocessing and features, single-lead pathway, LR/RF/XGBoost/MLP with patient-level CV and evaluation; backend authentication and RBAC, patients (C1), devices (C2); simulator and ingestion of C3–C5; first predictions (C7) | Planned |
| **3. Device, XAI and alerts** | ESP32 firmware (sensors, SQI, SD buffering, reconnection, TLS), connectivity (C6), SHAP/LIME (C8/C9), early-warning engine (C10), symptoms (C11), weights (C12), dashboard and app feature screens | Planned |
| **4. Evaluation and hardening** | Model, XAI (agreement, stability, latency), alerting and system evaluation; demonstration on **20 December 2026**; final optimisation and submission the following week | Planned |

## 10. Phase 7/8 addendum (wearable simulator, firmware source, contextual monitoring)

This addendum extends the Phase 1-6 architecture without replacing prior component status. It documents software that is implemented for local demonstration and source that is present but not hardware-verified.

### 10.1 Phase 7 — wearable simulator and firmware source

| Component | Phase 7 status | Notes |
|---|---|---|
| Wearable simulator (`wearable/simulator/`) | **IMPLEMENTED (software demo)** | Publishes real MQTT payloads to local Mosquitto (`127.0.0.1:1883` default). Scenarios A-G cover stable, elevated ECG replay, high motion/poor quality, sensor disconnection, network interruption/backfill, low battery, recovery demo. QoS 1 publishes via paho-mqtt; evidence JSONL supported. |
| PTB-XL ECG replay in simulator | **IMPLEMENTED (public dataset replay)** | Uses `backend.services.ecg.load_ptbxl_replay_window(ecg_id)`. Demo evidence uses `ecg_id=3` (stable, below threshold) and `ecg_id=17` (elevated, above threshold). 10 s, 12-lead, 1000 samples, 100 Hz, mV, primary lead II. Synthetic vitals and public PTB-XL ECG are **not** synchronised real-patient data. |
| Offline buffer/backfill | **IMPLEMENTED (software)** | JSONL buffer preserves original `(device_id, boot_id, stream, seq)` identities; replay publishes vitals to `.../backfill/vitals` with `delivery_mode=backfill`. Backend dedupe remains the persistence safety net. |
| ESP32 firmware source (`wearable/firmware/`) | **SOURCE PRESENT / NOT HARDWARE-VERIFIED** | Modular source (acquisition, Wi-Fi/MQTT, SD buffer, heartbeat/status, debug). PubSubClient publishes QoS 0; retained status + LWT present. No PlatformIO/Arduino CLI in workspace; compile/upload not executed; no bench sensor/human ECG verification. See `wearable/firmware/BUILD_STATUS.md`. |
| Raw ADC firmware ECG | **NOT INFERENCE INPUT** | Firmware publishes `adc_counts` (`RAW_ADC_NOT_INFERENCE_INPUT` boundary). Frozen model inference requires calibrated mV and explicit schema/lead checks. |

### 10.2 Phase 8 — contextual monitoring and stored-ECG inference

| Component | Phase 8 status | Notes |
|---|---|---|
| Stored-ECG inference (`POST /api/v1/ecg/<recording_id>/infer`) | **IMPLEMENTED** | Explicit clinician/admin action. Validates frozen pathway/model id, calibrated mV waveform/lead/schema, runs Phase 3 preprocessing/features and frozen Phase 4 model, persists prediction/latency, audits. MQTT subscriber/worker never runs inference. |
| Contextual policy engine (`config/contextual_policy.json`, `backend/services/contextual/*`) | **IMPLEMENTED** | Versioned policy `cardiomon-contextual-research@1.0.0` (v1.0.0, research Demonstration policy, not clinically validated). Pure rule evaluation + persistence service. No combined clinical risk probability, no diagnosis, no emergency triage decision, no clinical recovery claim. |
| Alert lifecycle / notifications | **IMPLEMENTED** | Reason-coded alerts with transitions, cooldown dedupe (repeat updates active alert), repeat escalation capped below critical, in-system notifications, audit events. Manual resolve explicit; auto-resolve only for eligible non-ECG categories and never implies clinical recovery. |
| Frontend-readiness endpoints | **IMPLEMENTED** | Policy, contextual review, alert history/resolve, patient monitoring aggregate, patient explanation view. See [api-data-contracts.md](api-data-contracts.md). |

### 10.3 End-to-end demo evidence (local)

End-to-end demo script: `scripts/demo_phase7_phase8.py`. Evidence: `results/metrics/phase7_phase8/demo_latency.json`.

- Stable PTB-XL replay `ecg_id=3`: score `0.13908850177418533` < threshold `0.15085023184503468` (class 0).
- Elevated PTB-XL replay `ecg_id=17`: score `0.2746845245952815` > threshold (class 1).
- SHAP completed; demo recorded `cache_hit=True`.
- Alert lifecycle transitions: `['created', 'acknowledged', 'resolved_manually']`.
- Demo latencies (ms, n=1 local run): preprocessing 17.57, feature extraction 13.57, model inference 21.86, ECG infer API 267.53, contextual decision 0.02, contextual persistence 1.61. Acquisition window is 10 s (PTB-XL replay); processing latencies start after full window available.

Focused tests reported as already verified: 6 Phase 7 tests passed, 8 Phase 8 tests passed, 22 combined Phase 8 + Phase 6 passed. Full regression was still being rerun at time of documentation; do not treat as final coverage.
