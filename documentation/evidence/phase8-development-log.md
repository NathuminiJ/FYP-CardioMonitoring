# Phase 8 Development Log — Contextual research policy and end-to-end demo

Date: 19 December 2026  
Status: local software demonstration completed; no clinical deployment or validation claimed.

## 1. Scope

Phase 8 added a versioned contextual monitoring policy, pure decision engine, persistence service, contextual routes, an explicit stored-ECG inference route and MQTT ECG metadata preservation. It uses existing frozen model results and telemetry context only. No model was retrained, redownloaded or re-extracted; thresholds remained unchanged (`B_single_lead__random_forest__v1`: `0.15085023184503468`; `A_multilead__xgboost__v1` unchanged).

All outputs are experimental research-software events. They are not diagnoses, emergency triage decisions, clinical validation, patient outcomes, clinician feedback or recovery statements.

## 2. Implementation

- `config/contextual_policy.json` defines `cardiomon-contextual-research@1.0.0`, version `1.0.0`, with technical demonstration thresholds, reason codes, priorities and cooldowns. It explicitly states it is not clinically validated and does not modify the frozen ECG model.
- `backend/services/contextual/policy.py` loads and validates the versioned policy.
- `backend/services/contextual/engine.py` is a pure evaluator: it maps one ECG result plus device/telemetry context into separate findings without mutating the database or performing inference.
- `backend/services/contextual/service.py` persists findings, creates/updates active alerts within the cooldown, and records audit/link data.
- `backend/routes/contextual.py` exposes contextual review/history endpoints through the existing Flask API with role/patient checks.
- Stored-ECG inference is an **explicit API call** on a persisted, calibrated PTB-XL replay recording. MQTT callbacks and the MQTT worker never perform model inference; they ingest/persist labelled payloads only.
- Repeats of the same finding update the active alert during the configured cooldown rather than creating duplicate active alerts.

Safety rules implemented and verified in the demo/tests:

- No combined unvalidated risk probability is produced; context remains separate findings.
- Poor/invalid ECG quality is marked `ECG_SIGNAL_INSUFFICIENT` and receives **no model inference**.
- Missing physiology is a separate finding (`PHYSIOLOGICAL_DATA_MISSING`), with null values and `missing_reason` preserved; zero is not treated as missing.
- Activity/motion does not suppress a completed ECG score event.
- A falling score never marks clinical recovery. ECG-score alerts close only through explicit manual resolution by an authorised clinician; non-ECG contextual workflow categories may auto-resolve as housekeeping and never imply clinical recovery.

## 3. Validation executed

| Command / check | Result |
|---|---|
| `.venv/bin/python -m pytest tests/backend/test_phase8.py -q` | **8 passed** in the focused run |
| Combined `tests/backend/test_phase8.py tests/backend/test_phase6.py` | **22 passed in 14.82s** |
| Full `./scripts/run_tests.sh` on 2026-12-19 | **all 11 checks passed**; 295 pytest passed in 34.20s, 59% branch coverage |
| Dashboard / frontend checks | Pint passed; PHPUnit 5 passed / 19 assertions; Flutter analyze passed; Flutter 16 passed |
| Integration checks | Backend health healthy; Cardio Track 200; Heart Guard assets 200; MQTT 10/10 QoS 1 messages in order |
| End-to-end demo | **PHASE 7 + 8 DEMO PASSED — research software demonstration only; not a clinical decision system.** |

Focused tests cover policy versioning/validation, frozen-threshold use without merged probability, missing/zero/stale/sensor/battery/symptom findings, no inference on poor ECG, API review/history access, alert cooldown/update behaviour and manual resolution.

## 4. Deterministic demo results

The combined demo (`documentation/evidence/phase7_phase8/demo_transcript.txt`) used labelled synthetic vitals plus public PTB-XL ECG replay; these sources are **not synchronised real-patient data**.

- Stable `ecg_id=3`: score `0.13908850177418533`, unchanged threshold `0.15085023184503468`, class 0.
- Elevated `ecg_id=17`: score `0.2746845245952815`, above threshold, class 1.
- SHAP status `completed`, `cache_hit=True` in the final demo; output space is uncalibrated positive-class probability. SHAP explains model behaviour only.
- Contextual alert reason `ECG_SCORE_ABOVE_FROZEN_THRESHOLD`, policy `cardiomon-contextual-research@1.0.0`, priority `high`; decision `0.02 ms`, persistence `1.61 ms`.
- Alert lifecycle transitions `['created', 'acknowledged', 'resolved_manually']`; clinician API/history/patient view returned 200.
- Poor-quality findings `['ECG_SIGNAL_INSUFFICIENT']` with no model inference on the invalid ECG.
- Missing-row findings `['PHYSIOLOGICAL_DATA_MISSING', 'SENSOR_DISCONNECTED']`; SpO2/temperature remained null with reasons.
- Scenario E backfill telemetry rows `boot_id=205`, `count=3`; identities deduplicated by the backend.

Measured latency components are in `documentation/evidence/phase7_phase8/demo_latency.json`; representative exact values are preprocessing `17.57 ms`, feature extraction `13.57 ms`, model inference `21.86 ms`, ECG infer API `267.53 ms`, SHAP API `132.13 ms`, contextual decision `0.02 ms`, contextual persistence `1.61 ms`, contextual review API `6.62 ms` and alert API `1.61 ms`. These are local backend/demo measurements after the 10 s ECG window was available; frontend delivery latency was not measured.

## 5. Evidence index

- [`phase7_phase8/demo_transcript.txt`](phase7_phase8/demo_transcript.txt) — full deterministic demo transcript.
- [`phase7_phase8/demo_latency.json`](phase7_phase8/demo_latency.json) — measured latency components.
- [`phase7_phase8/sim_a_evidence.jsonl`](phase7_phase8/sim_a_evidence.jsonl) — Scenario A live publish records.
- [`phase7_phase8/run_tests_summary.txt`](phase7_phase8/run_tests_summary.txt) — full-suite summary.
- [`../testing/phase8-testing-report.md`](../testing/phase8-testing-report.md) — commands, counts, evidence and blockers.
- [`phase8-research-results.md`](phase8-research-results.md) — research interpretation and limits.

## 6. Limits and blockers carried forward

- Firmware compile/upload/hardware testing remains blocked: `NO_PLATFORMIO`, `NO_ARDUINO_CLI`, no confirmed board/port or hardware.
- iOS simulator verification from Phase 1 remains outstanding in this workspace.
- No clinical validation, NHK data, human-connected ECG testing, clinician feedback, patient outcome or medical-device claim is made.
