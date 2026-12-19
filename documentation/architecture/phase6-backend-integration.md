# Phase 6 — Backend integration architecture

| Item | Value |
|---|---|
| Document status | v1.0, 19 December 2026 (Phase 6 vertical slice, local/uncommitted at time of writing) |
| Scope | Flask/SQLite research backend that connects the Phase 2–5 artefacts to the two user interfaces |
| Research position | This is a research/demonstration prototype. It is **not** a medical device. Scores are uncalibrated MI-proxy classifier outputs, not predictions of post-discharge ACS deterioration. |

## 1. Purpose

Phases 1–5 produced a verified PTB-XL pipeline, two frozen research models and genuine SHAP/LIME explanations, but those artefacts were only reachable from Python scripts. Phase 6 exposes them through the existing Flask API so that a clinician or patient interface can register patients, assign devices, ingest telemetry, run inference on a real ECG replay, retrieve an explanation and review summaries — all through documented, validated, role-protected endpoints.

The implementation deliberately **extends the existing Flask/SQLite stack**. No new framework, message bus, datastore or cache was introduced, and no Phase 1–5 generated artefact was deleted or regenerated.

## 2. Component map

```
Cardio Track / Heart Guard / local client
        |  HTTPS/JSON (loopback in development), Bearer JWT
        v
Flask app factory (backend/app.py)
  - response envelope, structured errors, request IDs, security headers
  - API blueprint v1 (backend/routes/__init__.py)
      auth.py       patients.py    devices.py    clinical.py
      telemetry.py  predictions.py health.py
        |
        +-- services/auth, security, authorization   (JWT, PBKDF2, RBAC, patient isolation)
        +-- services/telemetry + schemas/telemetry    (C4 validation, idempotence)
        +-- services/ecg                               (raw mV replay -> Phase 3 features)
        +-- services/model_registry + model_runtime    (pinned models, checksums, inference)
        +-- services/predictions                       (persistence + input-quality metadata)
        +-- ml_engine/explainability/service.py        (SHAP primary, LIME secondary)
        +-- services/demo                              (deterministic synthetic seed)
        v
SQLite (backend/database/models/*)  +  frozen artefacts under results/experiments/phase4-fast-20261218/

Separate process (never started by the Flask reloader):
  backend/mqtt_ingest.py  -- dedicated MQTT subscriber -> bounded queue -> single DB worker
        ^
        | MQTT QoS 1, topic cardiomon/v1/devices/<device_id>/<stream>
Mosquitto 127.0.0.1:1883 (local loopback broker)
```

## 3. Frozen model contract

The inference path never guesses a model from the number of supplied features. Both APIs require an explicit `pathway` and `model_id`, and both are checked against a frozen allow-list and the Phase 4 manifest.

| Pathway | Pinned `model_id` | Feature count | Use |
|---|---|---|---|
| `A_multilead` | `A_multilead__xgboost__v1` | 397 | Clinical, 12-lead research pathway |
| `B_single_lead` | `B_single_lead__random_forest__v1` | 45 | Wearable, lead-II research pathway |

Layered verification in `backend/services/model_registry.py` and `backend/services/model_runtime.py`:

1. `pathway` and `model_id` must match the allow-list and the manifest's `selected_artifact_aliases`.
2. `experiment_manifest.json` is loaded only after its SHA-256 sidecar (`experiment_manifest.sha256`, verified value `687e65014f60a30648333d18ebd6e9f488770ca091939a025d5da5ac552a788e`) matches the file.
3. Each frozen feature-schema file's checksum must match the manifest entry.
4. `FrozenModel`, via `Phase4InferenceService`, re-checks each model artifact SHA-256 on load.
5. `validate_feature_vector` requires the exact feature **names and order** and the exact schema version (`1.0.0`); missing, extra, non-numeric or non-finite values are rejected. Feature count is never used to choose a model.

Frozen thresholds and parameters are not modified anywhere in Phase 6 (for example the wearable threshold `0.15085023184503468`).

## 4. Two inference pathways

`POST /api/v1/ecg` accepts two mutually exclusive input modes. Both persist an `ECGRecording`, a `Prediction` and measured latency metadata, and both use the same frozen model runtime.

### 4.1 Precomputed-feature pathway (research/compatibility)

The client supplies a `features` object plus explicit `pathway`, `model_id` and optional `feature_schema_version`. The service validates the exact schema and runs inference. This pathway exists so that Phase 4 validation-fold rows and automated tests can exercise the frozen models deterministically; it is **not** a substitute for the genuine signal pathway and is documented as a research/compatibility route. A wrong pathway or incompatible schema returns `422 WRONG_PATHWAY` / `FEATURE_SCHEMA_MISMATCH`.

### 4.2 Raw calibrated ECG pathway (genuine research flow)

The client supplies `samples_mv` (mV), `sampling_frequency_hz`, `leads`, `units` and provenance fields. `backend/services/ecg.py`:

- requires the 100 Hz PTB-XL sampling rate, mV units and the exact PTB-XL lead order containing lead II;
- rejects uncalibrated ADC counts, a wrong lead order, wrong sample shape and non-finite samples;
- runs the **same Phase 3** `prepare_record`, quality gate, baseline/morphology extractors and `combine_features` used to build the frozen 45-feature schema;
- validates the resulting vector against the exact frozen schema before inference;
- rejects a record whose lead-II signal quality is unusable.

`load_ptbxl_replay_window(ecg_id)` loads a real 10 s / 100 Hz PTB-XL record in mV for deterministic replay. Demonstration output must be labelled as a public-dataset replay, never as a physical wearable reading.

## 5. C4 telemetry and device identity

`backend/schemas/telemetry.py` validates the C4 vitals payload; `backend/services/telemetry.py` persists it. Key contract rules:

- `value: null` is preserved as missing (with `missing_reason`); an actual `0.0` is stored as a real reading. JSON `null` is never coerced to zero.
- `device_id` is the **internal registered-device UUID**, not a topic label or serial alias. The device must exist and be active.
- A device must have an active patient assignment; unassigned devices are rejected with `403 DEVICE_UNASSIGNED`.
- Message identity is `(device_id, boot_id, stream, seq)`. Replays are idempotent: the first insert returns `201`, a duplicate returns `200` with `duplicate: true` and no partial write.
- The HTTP mirror `POST /api/v1/telemetry/vitals` exists for deterministic verification/demo and is restricted to `admin`/`clinician` roles. MQTT remains the device-originated path.

The dedicated subscriber `backend/mqtt_ingest.py` checks that the topic `device_id` and the payload `device_id` match, filters only the expected device streams, uses a bounded queue and a single database worker, uses safe sessions (no inference in MQTT callbacks), reconnects on broker loss, logs structured errors and shuts down gracefully.

## 6. Explanations

`POST /api/v1/predictions/<id>/explanations` uses `ml_engine/explainability/service.py`: SHAP is the primary method, LIME is secondary. Explanations are linked to a real `prediction_id`, cache-keyed on `artifact_sha256`, and report their output space as uncalibrated positive-class probability. Cache hits still enforce patient-level authorization (a second patient cannot read a cached payload for another patient's prediction). Explanation failure is explicit: status `failed` with a `failure_reason`, never a fabricated explanation.

## 7. Health semantics

`GET /api/v1/health` keeps the Phase 5 contract (`healthy` / `degraded` / `unhealthy`) and adds a non-critical `frozen_models` check:

| Check | Critical | Failure effect |
|---|---|---|
| `database` (`sql_select_1`) | yes | `unhealthy`, HTTP 503 |
| `mqtt_broker` (`tcp_connect`) | no | `degraded` |
| `frozen_models` (`manifest_sha256_and_artifacts`) | no | `degraded` |

`init_db()` no longer aborts application creation when the database is unavailable; the health endpoint reports the condition instead.

## 8. Demonstration and credentials

`scripts/demo_phase6.py` seeds a deterministic SQLite database, launches the MQTT subscriber as a **separate process** (never under the Flask reloader), publishes labelled synthetic telemetry twice to prove deduplication, replays a real PTB-XL record through the genuine pathway, retrieves a real SHAP explanation, checks dashboard totals, verifies patient isolation and checks persisted relationships.

All demo passwords come from `CARDIOMON_DEMO_PASSWORD`; no password is hardcoded or printed. `seed_demo()` refuses to run in a `production` configuration. Database files, `.env` secrets and logs are gitignored.

## 9. Research limits carried forward

- PTB-XL MI labelling is a research proxy, not post-discharge ACS deterioration (L-01, L-33).
- SHAP/LIME explain an uncalibrated estimator, not a clinical risk (L-42).
- Synthetic telemetry, PTB-XL replay and physical wearable readings are separately labelled via `data_origin` and `delivery_mode` (TDR-014); none are presented interchangeably.
- `broker_to_persist_ms` and API latencies are local loopback measurements, not wearable-to-cloud or end-to-end alert latency.
- Early-warning rules, native firmware, NHK clinical data and extended optimisation remain planned (see `PROJECT_STATUS.md`).
