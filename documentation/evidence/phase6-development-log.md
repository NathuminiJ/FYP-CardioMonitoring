# Phase 6 Development Log — Backend integration

Date: 19 December 2026
Status: local completion commit prepared; Phase 1–5 work and generated artefacts preserved.

## 1. Objective

Finish an essential Phase 6 Flask backend before the demonstration: connect the verified Phase 2–5 models and explanations to the API, ingest C4 telemetry through a dedicated MQTT subscriber, and provide deterministic, honest evidence — without retraining models, deleting generated artefacts, or committing secrets/data/binaries.

## 2. Approach taken

The existing uncommitted vertical slice was preserved and completed rather than replaced. The stack decisions were fixed: Flask/SQLite, `Phase4InferenceService` + `FrozenModel`, and `ExplanationService` stay; no new backend, cache, queue service or migration framework was introduced.

Work streams:

1. **Explicit model registry/runtime** (`backend/services/model_registry.py`, `backend/services/model_runtime.py`): pinned allow-list, manifest sidecar verification before load, per-schema and per-artifact SHA-256 checks, exact feature-name/order/version validation. No feature-count inference.
2. **Prediction API** (`backend/routes/predictions.py`, `backend/services/predictions.py`): raw ECG and precomputed-feature modes, persistence, input-quality gating, measured latencies; SHAP/LIME endpoints with patient-level authorization on cache hits.
3. **Raw ECG service** (`backend/services/ecg.py`): real PTB-XL mV replay through the Phase 3 preprocessing/feature pipeline; rejects ADC counts, wrong fs, wrong leads/units and low signal quality.
4. **C4 telemetry** (`backend/schemas/telemetry.py`, `backend/services/telemetry.py`, `backend/routes/telemetry.py`): null/zero preservation, registered-device and active-assignment validation, idempotence on `(device_id, boot_id, stream, seq)`.
5. **MQTT subscriber** (`backend/mqtt_ingest.py`): dedicated process, topic/identity checks, bounded queue, single DB worker, safe sessions, structured errors, reconnection, graceful shutdown, no inference in callbacks.
6. **Demo hardening** (`backend/services/demo.py`, `backend/cli/seed_demo.py`): credentials only from `CARDIOMON_DEMO_PASSWORD`; production seeding blocked; no password in tracked source or output.
7. **Health/settings/bootstrap** (`backend/routes/health.py`, `backend/services/health_service.py`, `backend/database/bootstrap.py`): Phase 5 health contract preserved, non-critical `frozen_models` check added, app creation tolerant of DB failure, `MAX_CONTENT_LENGTH` restored.

## 3. Executed commands and outcomes

| # | Command | Outcome |
|---|---|---|
| 1 | `.venv/bin/ruff check .` / `.venv/bin/ruff format --check .` | All checks passed; 180 files formatted |
| 2 | `.venv/bin/python -m pytest tests/backend/test_phase6.py -q` | 14 passed in 13.64s (after adding unassigned-device/role tests) |
| 3 | `scripts/stop_all.sh backend && scripts/start_backend.sh --background` | Backend restarted on 127.0.0.1:5001; healthy |
| 4 | `curl -fsS http://127.0.0.1:5001/api/v1/health` | `healthy`; frozen_models check up (new process) |
| 5 | `PYTHONPATH=. CARDIOMON_DEMO_PASSWORD='<local>' .venv/bin/python scripts/demo_phase6.py` | PHASE 6 DEMO PASSED |
| 6 | `./scripts/run_tests.sh` | All 11 checks passed; 280 pytest in 31.45s; 58% coverage; 5 PHPUnit/19 assertions; 15 Flutter; 10/10 MQTT |

## 4. Defects found and fixed

- Health regression from the latest settings/bootstrap edits (app factory aborting on DB failure; content-length limit lost) — fixed and re-verified with a live probe.
- Telemetry accepted readings from unassigned devices and allowed patients to use the HTTP mirror — fixed with `DEVICE_UNASSIGNED`/`FORBIDDEN` and covered by a new test.
- MQTT ECG path could persist a recording without an active assignment — now rejected with a structured warning.
- Demo replay record 1 produced a SHAP cache hit; switched to `PHASE6_REPLAY_ECG_ID` default 3 so the committed evidence shows a fresh, genuine SHAP computation.

## 5. Data provenance and safety during development

- No model was retrained; thresholds and frozen parameters unchanged.
- No dataset, model binary, local database, `.env`, log or large generated artefact was added to the commit.
- The local demo database `backend/instance/phase6_demo.db` is gitignored and never contains identifiable data; all profiles are synthetic.
- The manifest sidecar `results/experiments/phase4-fast-20261218/experiment_manifest.sha256` was verified before any model load (SHA-256 `687e65014f60a30648333d18ebd6e9f488770ca091939a025d5da5ac552a788e`).

## 6. Deferred work (unchanged)

Optional async explanation jobs, Flask-Migrate, Redis/Celery, expanded admin tooling and performance tuning remain deferred. Native firmware, simulator, NHK clinical data and early-warning rule evaluation remain planned in `PROJECT_STATUS.md`.

## 7. Evidence index

- [`phase6/phase6_demo.txt`](phase6/phase6_demo.txt) — full deterministic demo transcript.
- [`phase6/run_tests_summary.txt`](phase6/run_tests_summary.txt) — full-suite key output.
- [`phase6/health_check.json`](phase6/health_check.json) — live health response.
- [`../testing/phase6-testing-report.md`](../testing/phase6-testing-report.md) — test strategy and results.
- [`phase6-research-results.md`](phase6-research-results.md) — interpretation and research limits of the demonstrated outputs.
