# Phase 8 — Contextual monitoring and stored-ECG inference

| Item | Value |
|---|---|
| Document status | v1.0, 19 December 2026 (Phase 8 research monitoring layer) |
| Scope | Versioned contextual policy engine, stored-ECG inference trigger, alert lifecycle/notifications, and frontend-readiness monitoring endpoints |
| Research position | Research demonstration only. Not a medical device. Not a diagnosis, not emergency triage, not a clinical deterioration prediction, and no clinical recovery claim. |

## 1. Purpose

Phase 8 adds a transparent, rule-based contextual monitoring layer on top of the frozen Phase 4 ECG model outputs and Phase 7 telemetry/device context. It is designed to make the system usable for a dashboard/mobile demo while keeping strict separation between:

- **Frozen ECG model output** (PTB-XL MI-proxy research classification) — unchanged.
- **SHAP/LIME explanation** — explains model behaviour only.
- **Contextual monitoring events** — reason-coded workflow/review signals from telemetry/device/patient-report context.

The layer does **not** compute a combined clinical risk probability, does not diagnose, and does not make emergency triage decisions.

Related: [phase7-wearable-simulator-and-firmware.md](phase7-wearable-simulator-and-firmware.md), [phase6-backend-integration.md](phase6-backend-integration.md), [api-data-contracts.md](api-data-contracts.md), [mqtt-topic-conventions.md](mqtt-topic-conventions.md), [technical-decision-records.md](technical-decision-records.md).

## 2. Component map

```text
MQTT-persisted ECGRecording (calibrated mV replay)   Telemetry / device / symptom context
              |                                               |
              | explicit clinician/admin action               |
              v                                               v
POST /api/v1/ecg/<recording_id>/infer             POST /api/v1/contextual/review
  - validates pathway/model_id (frozen allow-list)   - loads stored prediction + latest context
  - validates mV waveform/lead/schema                 - evaluates versioned policy (pure engine)
  - Phase 3 preprocessing/features (same code path)   - persists Alert + transitions + Notification
  - Frozen Phase 4 model inference                    - no combined clinical risk score
  - stores Prediction + input_quality                 - no auto clinical recovery
              |                                               |
              +-------------------+---------------------------+
                                  v
                     Frontend-readiness read endpoints
               GET /api/v1/patients/<id>/monitoring
               GET /api/v1/alerts/<id>/history
               GET /api/v1/explanations/<id>/patient-view
               POST /api/v1/alerts/<id>/resolve (manual, explicit)
```

## 3. Stored-ECG inference (explicit, genuine path)

Implementation: `backend/routes/recordings.py`, `backend/services/ecg.py`, `backend/services/predictions.py`, `backend/services/model_registry.py`.

### 3.1 Why explicit

MQTT ingestion persists ECG packets but **never runs AI inference** in MQTT callbacks or the ingestion worker (`backend/mqtt_ingest.py`). Inference is triggered only by an authenticated API call so the model boundary is auditable and the ingestion path remains safe/idempotent.

### 3.2 Endpoint

`POST /api/v1/ecg/<recording_id>/infer` (JWT, clinician/admin only):

- Requires `pathway` and `model_id`; selection is never inferred. Values must resolve to a frozen model spec.
- Loads stored ECG recording waveform (`samples`, `leads`, `unit`, `fs_hz`).
- Runs `process_raw_ecg_window(...)` which enforces calibrated mV input, expected sampling/lead contract, Phase 3 signal-quality checks, preprocessing, and exact frozen schema feature extraction.
- Rejects/marks unusable input as appropriate; poor ECG quality produces no usable model score for interpretation (quality gate is in the Phase 3 pipeline).
- Runs frozen Phase 4 model via the existing model runtime/registry checks (manifest SHA-256 sidecar, artifact/schema checksums, exact feature names/order/schema version).
- Persists `Prediction` with input-quality/latency metadata (`preprocessing_ms`, `feature_extraction_ms`, model inference timing in stored prediction metadata).
- Writes audit event `ecg.infer_stored_recording`.
- Returns the stored prediction payload; response labels source as `mqtt_persisted_recording` and mode as `raw_ecg`.

`GET /api/v1/ecg/<recording_id>` returns recording metadata/waveform summary including signal quality, data origin, delivery mode, source ref, and linked prediction id (patient access enforced).

### 3.3 Frozen-model constraints (unchanged)

- Model IDs unchanged: `B_single_lead__random_forest__v1` (Pathway B), `A_multilead__xgboost__v1` (Pathway A).
- Wearable/demo threshold unchanged: `0.15085023184503468` for `B_single_lead__random_forest__v1`.
- No retraining, dataset redownload, feature changes, or threshold changes.

## 4. Contextual monitoring policy

Implementation: `config/contextual_policy.json`, `backend/services/contextual/policy.py`, `backend/services/contextual/engine.py`, `backend/services/contextual/service.py`.

### 4.1 Policy identity and status

- Policy id: `cardiomon-contextual-research`
- Version: `1.0.0`
- Identifier: `cardiomon-contextual-research@1.0.0`
- Status: **research Demonstration policy — not clinically validated**
- Label: **RESEARCH MONITORING EVENT — experimental, not a diagnosis or emergency triage decision**

The policy is a plain JSON file loaded and validated at runtime (`load_policy()`); missing keys, malformed reason codes, invalid thresholds, or parse errors fail closed with `POLICY_ERROR`. A short TTL cache is used for reads.

### 4.2 Reason codes (versioned)

The policy defines transparent reason codes and categories:

| Reason code | Category | Priority |
|---|---|---|
| `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` | experimental_ecg_classification | high |
| `ECG_SIGNAL_INSUFFICIENT` | insufficient_ecg_signal_quality | medium |
| `PHYSIOLOGICAL_DATA_MISSING` | missing_physiological_data | medium |
| `MONITORING_DATA_STALE` | stale_monitoring_data | medium |
| `SENSOR_DISCONNECTED` | sensor_disconnection | medium |
| `DEVICE_CONNECTIVITY_INTERRUPTION` | device_connectivity | high |
| `BATTERY_LOW` | device_maintenance | info |
| `SYMPTOM_REQUIRES_REVIEW` | patient_reported_symptom | medium |

Priority labels are informational/review-oriented (`Informational`, `Review required`, `High-priority review`). The policy safety note explicitly states outputs are experimental workflow priorities, not clinically validated emergency triage levels.

### 4.3 Thresholds / parameters (research demonstration)

Configured in `config/contextual_policy.json` (not clinical reference ranges):

- `low_battery_percent`: 20.0
- `critical_battery_percent`: 10.0
- `stale_after_s`: 120.0
- `min_acceptable_signal_quality`: ["good", "acceptable"]
- `poor_signal_quality`: ["poor", "bad", "unusable"]
- `escalate_after_repeats`: 3
- `symptom_codes_requiring_review`: chest_pain, shortness_of_breath, dizziness, palpitations, fatigue
- per-category cooldowns (`cooldown_s`) for repeat handling.

### 4.4 Decision rules and separation

`evaluate()` (`engine.py`) is pure (no DB, no model execution): it reads an already-computed frozen ECG prediction and independently supplied context.

- **ECG model result:** uses the frozen prediction's own threshold verbatim. A score at/above threshold produces `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` with evidence (`prediction_id`, score, threshold, model). A falling score never marks a patient clinically recovered.
- **ECG quality gate:** poor/unacceptable ECG signal quality produces `ECG_SIGNAL_INSUFFICIENT`; no classification score should be interpreted from that window.
- **Missing data:** missing physiological fields/sensor availability produce separate findings (`PHYSIOLOGICAL_DATA_MISSING` / `SENSOR_DISCONNECTED`) with missing reasons preserved; no fabricated normal values.
- **Stale/connectivity/battery/symptoms:** evaluated independently with reason-coded findings.
- **No combined clinical risk:** engine does not invent a combined cardiovascular probability. Model classification and contextual reasons remain separately identifiable.

## 5. Alert persistence, dedupe, escalation and lifecycle

Implementation: `backend/services/contextual/service.py`, `backend/database/models/clinical.py` (Alert/Notification/AuditLog).

### 5.1 Persistence

`evaluate_and_persist()` evaluates the policy and persists findings atomically:

- Creates `Alert` rows with category, priority, status (`open`), reason, title, data origin, prediction/device linkage where available.
- Stores details including `reason_code`, `rule_version`/policy id, parameters, observations, evidence, context summary, repeat count, separation note (model explanation vs contextual reasons), and a `transitions` trail.
- Creates in-system `Notification` rows for clinicians (and linked patient user where present). Messages explicitly state research/experimental/non-diagnosis framing. No SMS/email/emergency service contact.
- Writes audit log entries (`contextual_alert.created`, `contextual_alert.repeat`, resolution actions).

### 5.2 Repeat/cooldown behaviour

For an active matching alert (same patient/category/reason, status open/acknowledged):

- If inside category cooldown: update existing alert (`repeated`) with `repeat_count`, last observation/seen timestamp, and transition; no duplicate alert row.
- If outside cooldown: treat as a new independent event.
- Escalation after configured repeats (`escalate_after_repeats=3`): low/info -> medium, medium -> high. Escalation is capped at high and **critical is never assigned automatically**.

### 5.3 Resolution rules

- **Manual resolution:** `POST /api/v1/alerts/<alert_id>/resolve` (clinician/admin). Records explicit transition (`resolved_manually`) with actor and notes; sets status resolved.
- **Auto-resolution:** only for non-ECG contextual categories (`device_connectivity`, `device_maintenance`, `insufficient_ecg_signal_quality`, `missing_physiological_data`, `sensor_disconnection`, `stale_monitoring_data`) and only when explicitly requested by the evaluation call (`auto_resolve=true`). It records "returned to stable demonstration state; no clinical recovery is inferred".
- **ECG alerts are not auto-resolved** by contextual recovery. A decreasing score never marks a patient clinically recovered.

## 6. API surface (Phase 8)

Details and request/response fields are listed in [api-data-contracts.md](api-data-contracts.md).

- `GET /api/v1/contextual/policy` (JWT): exposes the exact versioned policy used for decisions.
- `POST /api/v1/contextual/review` (JWT, clinician/admin): evaluates stored prediction + context; persists alerts/notifications; optional `auto_resolve` for eligible non-ECG categories.
- `GET /api/v1/alerts/<alert_id>/history` (JWT, patient access enforced): alert transition/history view.
- `POST /api/v1/alerts/<alert_id>/resolve` (JWT, clinician/admin): manual resolution.
- `GET /api/v1/patients/<patient_id>/monitoring` (JWT, patient access enforced): frontend-ready aggregate (latest vitals, device status, sensor availability, latest model result, active alerts, notification count, safety note).
- `GET /api/v1/explanations/<explanation_id>/patient-view` (JWT, patient access enforced): patient-friendly SHAP/LIME summary with explicit limitations.
- `POST /api/v1/ecg/<recording_id>/infer` (JWT, clinician/admin): explicit stored-ECG frozen-model inference (see §3).

## 7. Evidence (local demo)

`scripts/demo_phase7_phase8.py` runs the local end-to-end flow (Mosquitto + MQTT subscriber + simulator + API). Evidence file: `results/metrics/phase7_phase8/demo_latency.json` (generated 2026-12-19).

Observed deterministic outcomes:

- Stable real PTB-XL replay `ecg_id=3`: score `0.13908850177418533` below threshold `0.15085023184503468` (predicted class 0).
- Elevated real PTB-XL replay `ecg_id=17`: score `0.2746845245952815` above threshold (predicted class 1).
- Genuine SHAP explanation completed; demo recorded `cache_hit=True`.
- Alert lifecycle transitions: `['created', 'acknowledged', 'resolved_manually']`.

Latency measurements from the demo JSON (n=1 each, local loopback/demo DB; not wearable-to-cloud latency):

| Metric | ms |
|---|---:|
| preprocessing | 17.57 |
| feature extraction | 13.57 |
| model inference | 21.86 |
| ECG infer API | 267.53 |
| SHAP API | 132.13 |
| contextual decision | 0.02 |
| contextual persistence | 1.61 |
| contextual review API | 6.62 |
| alert API | 1.61 |
| broker_to_persistence | 0.0 (coarse demo measurement) |

The JSON also notes: ECG acquisition window is 10 s for PTB-XL replay; reported processing latencies start after the complete window is available. Frontend delivery latency is not measured by this backend-only script.

## 8. Tests and limits

- Focused tests already verified (reported by implementation): 6 Phase 7 tests passed, 8 Phase 8 tests passed, 22 combined Phase 8 + Phase 6 passed.
- Full regression was still being rerun at the time of writing; do not cite a final full-suite count as complete.

Limits (carried forward):

- PTB-XL labels are an MI-proxy research task, not post-discharge ACS deterioration.
- Synthetic telemetry and public PTB-XL ECG replay are not synchronised clinical measurements.
- Contextual outputs are research workflow aids with transparent rules; they are not clinically validated and must not be presented as diagnosis/triage/recovery decisions.
- Raw ADC firmware ECG is not inference-ready (see Phase 7 doc).
