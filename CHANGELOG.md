# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0.0, minor versions mark completed project phases.

## [Unreleased]

Phase 14 (healthcare UI/UX redesign):
- Changed: Cardio Track now has a prioritised review queue, separate connectivity/signal/freshness indicators, a plain-language classification summary with research detail in disclosures, an alert workflow and tabbed research analytics.
- Changed: Heart Guard was redesigned for non-technical and older patients. It has plain language, large reading cards, separate symptom and weight forms, and stale and disconnected states. Scores, thresholds, model names and hardware part names are no longer shown to patients.
- Fixed: Heart Guard null-id crash, 200% text overflow, a disconnected device shown as connected, and a tablet vitals-grid wrap.
- Fixed: Cardio Track contrast. Primary buttons moved from teal-600 to teal-700, and secondary text from slate-400 to slate-500.
- Added: Phase 14 design rationale, personas and journeys (design assumptions), usability checklist (self-check), before/after comparison, accessibility assessment, testing report, `scripts/capture_phase14.py` and before/after screenshots. Tests: 16 PHPUnit, 30 Flutter.

Phase 13 (final demonstration preparation):
- Fixed: the simulator test fixture no longer publishes to the live demo device, so no spurious HR 0 appears.
- Fixed: the Cardio Track LIME condition display.
- Fixed: the ESP32 firmware now compiles with PlatformIO. Local headers were renamed to `cardiomon_config.h` / `cardiomon_pin_map.h` to avoid a toolchain `config.h` collision, and the ArduinoJson v7 and PubSubClient connect-with-will APIs were corrected. Not flashed or hardware-tested.
- Added: genuine screenshots, `DEMO_REFERENCE.md`, `VIVA_PREPARATION.md`, `scripts/capture_screenshots.py` and the encrypted `scripts/backup_project.sh`.
- Deferred: Heart Guard session persistence across browser refresh.

Phases 9–12: Cardio Track clinician dashboard and Heart Guard Flutter Web patient app built on the real Flask API (authentication, monitoring, real PTB-XL ECG waveform, frozen-model classification, SHAP/LIME, alert acknowledgement/resolution, symptoms, weights, devices, notifications); `scripts/demo_control.sh` demonstration commands; regression suite 11/11 passing. See `DEMO_GUIDE.md`.

Phase 4 fast-profile comparative ML run executed (`phase4-fast-20261218`) after explicit training authorisation. See `documentation/testing/phase4-testing-report.md` and `documentation/evidence/phase4-research-results.md`.

Phase 5 fast-profile SHAP/LIME explainability executed for frozen selected models only (no retraining). See `documentation/testing/phase5-testing-report.md` and `documentation/evidence/phase5-research-results.md`.

Phase 6 essential Flask/SQLite backend integration completed and verified: pinned frozen-model inference, C4 telemetry via a dedicated MQTT subscriber, raw PTB-XL replay, SHAP/LIME endpoints and role-protected clinical APIs. See `documentation/testing/phase6-testing-report.md`, `documentation/architecture/phase6-backend-integration.md` and `documentation/evidence/phase6-research-results.md`.

### Added (Phase 6, local)
- `backend/services/model_registry.py` and `model_runtime.py`: explicit pathway/model allow-list, manifest SHA-256 sidecar verification before load, per-schema/per-artifact checksums and exact feature-name/order/version validation (no feature-count inference; no threshold changes).
- `backend/services/ecg.py`: raw calibrated PTB-XL Lead II mV replay through the frozen Phase 3 preprocessing/feature pipeline; rejects ADC counts, wrong fs/units/lead order, malformed windows and low signal quality. Precomputed-feature inference remains a separate, documented research pathway.
- `backend/routes/predictions.py`, `services/predictions.py`: `POST /api/v1/ecg` (raw and precomputed modes), `GET /api/v1/predictions/<id>`, SHAP/LIME explanation endpoints with measured latency and patient-level authorization on cache hits; explicit `failed` status for explanation errors.
- `backend/schemas/telemetry.py`, `services/telemetry.py`, `routes/telemetry.py`: C4 validation preserving `null` vs `0`, registered-device and active-assignment checks, idempotence on `(device_id, boot_id, stream, seq)`, clinician/admin-only HTTP mirror.
- `backend/mqtt_ingest.py`: dedicated MQTT subscriber process with topic/payload identity checks, bounded queue, single DB worker, safe sessions, reconnection, structured errors and graceful shutdown; no inference in callbacks.
- `backend/routes/{auth,patients,devices,clinical}.py`, `services/{auth,security,authorization,audit,demo}.py`, `backend/cli/seed_demo.py`, `backend/database/{base,bootstrap.py,models/}`: JWT login/refresh/logout, PBKDF2 hashing, RBAC and patient isolation, patient/device APIs, alerts/notifications/symptoms/weights, dashboard summary, audit logging, environment-driven demo seeding (production seeding disabled).
- `backend/services/health_service.py`: non-critical `frozen_models` readiness check (`manifest_sha256_and_artifacts`) added while preserving the Phase 5 `healthy/degraded/unhealthy` contract; `init_db()` no longer aborts app creation on DB failure; `MAX_CONTENT_LENGTH` restored.
- `scripts/demo_phase6.py`, `tests/backend/test_phase6.py` (14 tests) and Phase 6 architecture/testing/log/results documentation with committed evidence under `documentation/evidence/phase6/`.

### Results (Phase 6 actual, research/demo only)
- Deterministic demo (`PHASE 6 DEMO PASSED`): one persisted row from two QoS 1 vitals publications (`spo2=None`, real `0.0` heart rate in tests); real PTB-XL `records100/00000/00003_lr` replay scored `0.13908850177418533` at frozen threshold `0.15085023184503468`, class 0; genuine SHAP `cache_hit=False` in `696.03 ms`.
- Focused suite 14 passed; full `scripts/run_tests.sh`: **280 pytest passed in 31.45s**, **58%** branch coverage, PHPUnit **5 passed / 19 assertions**, Flutter **15 passed**, MQTT **10/10**; live health `healthy` with `frozen_models` up.
- No retraining, no threshold/parameter change and no Phase 1–5 artefact deleted or regenerated. No ACS/deterioration, diagnostic or end-to-end latency claim.

### Added (Phase 7, local; executed, not yet committed at documentation time)
- Python wearable simulator (`wearable/simulator/`): scenarios A–E over paho MQTT QoS 1 to the local broker, explicit `data_origin`/`delivery_mode` and C4 identity/dedupe, JSONL evidence, null/zero preservation, public PTB-XL `ecg_id=3` calibrated mV replay (1000x12 / 100 Hz / Lead II) and backfill with 3 deduped rows. No synthetic ECG waveform is generated; the ECG topic carries only public PTB-XL replay in mV.
- Modular ESP32 firmware source (`wearable/firmware/src/`): sensor/connectivity modules with PubSubClient QoS 0. Source only: compile, upload and hardware verification were **not** executed (no PlatformIO/Arduino CLI, no confirmed board/wiring). Raw ADC ECG is not an inference input.
- Focused Phase 7 suite: 6 passed. Frozen models and threshold unchanged; no retraining, redownload or feature-extraction re-run.

### Results (Phase 7 actual, research/demo only)
- Scenario/backfill evidence: `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl`; 6/6 focused tests passed.
- Device claims remain limited: no real wearable physiological recording, no bench ADC capture and no compiled firmware artefact (L-14/L-34/L-45).

### Added (Phase 8, local; executed, not yet committed at documentation time)
- Versioned `cardiomon-contextual-research@1.0.0` policy: pure transparent engine, contextual persistence service and contextual routes.
- Explicit stored-ECG inference route; MQTT preserves ECG metadata. No inference in MQTT callbacks or the ingestion worker.
- Safety behaviour: poor ECG quality returns `ECG_SIGNAL_INSUFFICIENT` with no inference; missing physiology is reported as `PHYSIOLOGICAL_DATA_MISSING`/`SENSOR_DISCONNECTED`; repeated events update the active alert within cooldown; manual resolution is recorded. No combined clinical risk probability, diagnosis, emergency triage or clinical recovery claim.
- Focused Phase 8 suite: 8 passed; combined Phase 8 + Phase 6: 22 passed in 14.82s.
- Checker fix: readiness tooling now accepts superseding document versions, so v1.3 RTM / v1.2 limitations do not break the gate (the exact old v1.1 rows need not be reinserted).

### Results (Phase 8 end-to-end demonstration, 19 December 2026)
- Demo passed with stable PTB-XL `ecg_id=3` score `0.13908850177418533` (below frozen threshold `0.15085023184503468`, class 0) and elevated `ecg_id=17` score `0.2746845245952815` (above threshold, class 1); SHAP completed with `cache_hit=True`.
- Alert transitions `['created','acknowledged','resolved_manually']`; poor-quality and missing-physiology scenarios produced the finding codes above; backfill produced 3 deduped rows.
- Full `./scripts/run_tests.sh`: 11/11 checks passed; **295 pytest passed in 34.20s**, 59% branch coverage; PHPUnit 5 passed / 19 assertions; Flutter 16 passed; MQTT 10/10 QoS 1 in order; live integration health `healthy` and UI assets 200. One local latency observation is recorded in `demo_latency.json` (n=1, not a benchmark).
- Evidence: `documentation/evidence/phase7_phase8/demo_transcript.txt`, `demo_latency.json`, `sim_a_evidence.jsonl`, `run_tests_summary.txt`. Phase 7/8 software work is complete locally, but uncommitted at documentation time; no push was performed.

### Added (Phase 5, local)
- `ml_engine/explainability/engine.py`, `schema.py`, `service.py` for SHAP/LIME generation, validation, and backend-facing cached explanation responses.
- `scripts/run_phase5.py`, `scripts/run_phase5_demo.sh`, `tests/ml_engine/test_phase5_explainability.py`.
- Phase 5 docs: architecture/log/results/testing report and TDR-051.

### Results (Phase 5 actual, PTB-XL proxy only)
- Clinical XGBoost SHAP: additivity max abs error 1.56e-07; mean single explanation 9.61 ms.
- Wearable RF SHAP: additivity max abs error 2.52e-05; mean single explanation 94.69 ms.
- LIME local surrogate fidelity poor/moderate (clinical mean abs error 0.681, wearable 0.322); used as directional local evidence only.

### Added (Phase 4, uncommitted follow-up work in progress)
- Leakage-safe Phase 4 modules: `ml_engine/models/{data,pipelines,artifact}.py`, `ml_engine/evaluation/{metrics,thresholds,bootstrap,calibration}.py`, `ml_engine/inference/phase4.py`, `ml_engine/explainability/readiness.py`.
- Orchestration/reporting: `scripts/run_phase4.py`, `scripts/generate_phase4_figures.py`, `scripts/generate_phase4_report.py`, `ml_engine/visualization/phase4.py`, `ml_engine/reporting/phase4_report.py`.
- Configs/logs/tests/docs: `config/phase4_fast.json`, `config/phase4_extended.json`, `tests/ml_engine/test_phase4_models.py`, Phase 4 evidence/report docs.

### Results (actual, PTB-XL proxy only)
- Frozen manifest/checksum and sealed fold-10 evaluation completed for 8 primary + 2 dummy models per pathway.
- Clinical Pathway A (best XGBoost): ROC-AUC 0.9588, recall 0.8502, specificity 0.9160, F1 0.7822.
- Wearable-feasibility Pathway B (selected RF): ROC-AUC 0.8260, recall 0.8116, specificity 0.6685, F1 0.5254; no B primary model met ROC-AUC>=0.85.
- SHAP/LIME readiness generated; SHAP/LIME explanations not executed. No post-discharge ACS, clinical, NHK, or wearable diagnostic claims.

## [0.2.0] - 2026-12-18

Phase 2–3: PTB-XL validation, labels, patient-separated partitions, preprocessing, signal quality, feature extraction and quality assurance. Recovered, verified and documented after an interrupted documentation pass; no full extraction was re-run because the existing outputs were complete and valid.

### Added

- **Reproducible PTB-XL pipeline** (`ml_engine/config.py`, `ml_engine/ptbxl/`, `ml_engine/pipeline/`, `scripts/process_ptbxl.sh`): frozen, hashed configuration; chunked and resumable extraction; official SHA-256-verified source data; explicit exclusion manifests.
- **Label engineering and cohorts** (`documentation/requirements/dataset-selection-and-justification.md`): MI-vs-rest primary cohort (19,920 records / 17,531 patients: 4,132 MI, 15,788 non-MI) and MI-vs-normal sensitivity cohort (13,042 records). Official patient-level folds 1–8 / 9 / 10 are used for train / validation / sealed test, with 0 patient overlap.
- **Preprocessing and signal quality** (`documentation/architecture/ecg-preprocessing-pipeline.md`): zero-phase 0.5–40 Hz filtering with a measured ST-distortion study, per-lead quality indices, R-peak detection and polarity checks, and a delineation agreement study against PTB-XL+ 12SL using training-only calibration and fold-9 reporting.
- **Two feature pathways** (`documentation/architecture/feature-engineering.md`): Pathway A with 397 multi-lead features and Pathway B with 45 single-lead (lead II) features; 19,920 ML-ready rows each; class-wise missingness reports; 57 automated QA checks per pathway (0 failures).
- **Research outputs:** `results/metrics/` summaries, `results/figures/phase2/` and `phase3/`, `results/tables/`, `results/phase2_phase3_research_summary.md`, and evidence under `documentation/evidence/phase2-phase3/`.
- **Documentation:** research limitations v1.1 (L-29–L-41 aligned with cross-references), Phase 2–3 testing report, OpenCode handover audit, technical decision records TDR-024–TDR-044, preprocessing and feature-engineering documents, RTM and status updates.
- **Phase 4 readiness gate:** a frozen protocol config and read-only checker verify the dataset/cohort/QA/docs gate. `run_training` remains `false`, so the checker cannot start comparative training.
- **Tests:** labels/splits, metadata validation, preprocessing, features, QA, pipeline runner/utilities, multimodal provenance and Phase 4 gate suites (`tests/`). Full suite: 244 pytest, 5 PHPUnit, 15 Flutter tests, plus live backend/dashboard/web/MQTT integration checks.

### Changed

- `PROJECT_STATUS.md` records Phase 2–3 as verified completion; model training, firmware, simulator and native iOS remain outstanding.
- `CHANGELOG.md` Phase 1 coverage figure (62 %) is retained as a historical snapshot; the Phase 2–3 full-repo figure is 57 % with a broader denominator, and targeted critical-module coverage is 89 %.

### Known issues

- No model has been trained: this release reports **no** accuracy, ROC-AUC or other performance result. PTB-XL MI labelling is a research proxy, not a predictor of post-discharge deterioration (L-01, L-33).
- Pathway B uses uncalibrated mV-scale features from a provisional lead II; wearable inference requires bench gain calibration or an amplitude-invariant sub-schema (L-38, L-41).
- The wearable simulator and ESP32 firmware are not implemented; the ESP32 Arduino core and iOS simulator runtime remain un-installed (L-14, L-22).
- Full `backend+ml_engine` branch coverage is 57 % because CLI/report/figure/orchestration modules are included; targeted critical-module coverage is 89 % (`run_assemble` orchestration remains 54 %, but was exercised by the verified full pipeline run).

## [0.1.0] - 2026-12-18

Phase 1: foundation and environment set-up. No clinical, machine-learning or explanation functionality is included in this release.

### Added

- **Repository structure** for the backend, ML engine, both user interfaces, wearable, infrastructure, datasets, results, tests, scripts and documentation.
- **Python environment.** Python 3.11 `.venv` with a pinned lock file of 165 packages (`requirements-lock.txt`) and direct dependency ranges in `requirements.txt`. Environment verification covers imports, `pip check` and smoke checks on synthetic data.
- **Backend API (Flask)** on `127.0.0.1:5001`:
  - application factory and validated environment configuration
  - `GET /api/v1/health`, reporting real database and MQTT-broker checks
  - a uniform JSON response envelope and structured error responses
  - security headers, a CORS origin allow-list, JWT error handlers
  - a development server without reverse-DNS lookups
- **PTB-XL 1.0.3 acquisition** (`ml_engine/data/`): resumable, concurrent downloads with official SHA-256 verification, path-traversal protection, provenance records, and checks on record counts and patient-level fold integrity. The metadata and all 21,799 records at 100 Hz were downloaded and verified (43,605 files).
- **Cardio Track** (Laravel 13, Blade, Tailwind CSS, Chart.js) on `127.0.0.1:8000`: a system-status page that shows live backend health and charts health-check latency, with responsive layout.
- **Heart Guard** (Flutter, bundle identifier `lk.apiit.cb012526.heartGuard`): a system-status screen that shows live backend health with stale-data handling. A self-contained web build is served on `localhost:3000`.
- **MQTT:** a loopback-only Mosquitto development configuration on `127.0.0.1:1883`, a publish-subscribe test script, topic conventions, and a template for authenticated, TLS-encrypted device connections.
- **Shared data contracts C1–C12**, documented but not yet implemented (patients, devices, ECG waveform packets, physiological telemetry, signal quality, connectivity, predictions, SHAP and LIME explanations, alerts, symptoms, weights). The REST response structure they use is implemented by the health endpoint.
- **Automation:**
  - dependency installation, environment and dataset verification
  - service start, stop and status
  - a unified test runner (`scripts/run_tests.sh`)
  - VS Code settings, launch configurations and tasks
- **Tests:** 57 pytest, 5 PHPUnit (4 feature tests and the Laravel scaffold example) and 15 Flutter tests, plus live integration probes.
- **Documentation:** architecture, data flow, technical decision records (TDR-001 to TDR-023), API and data contracts, requirements traceability, research limitations, security, privacy and ethics, reproducibility, installation guide, Phase 1 testing report and development log.

### Security

- `.env` files are generated with random secrets and owner-only permissions (0600). They are excluded from Git, together with datasets, databases, logs and build output.
- Every development service binds to `127.0.0.1` only. This was verified from the LAN address.
- A Chrome network log of both user interfaces recorded no third-party requests ([`ui_network_check.txt`](documentation/evidence/phase1/ui_network_check.txt)).
- Dependency audits found no known vulnerabilities: `composer audit`, `npm audit`, and `pip-audit` on 165 pinned Python packages.

### Known issues

- Native iOS builds are blocked until the Xcode first-launch tasks and the iOS platform are installed (administrator action). Flutter Web is the verified fallback.
- The ESP32 Arduino core is not installed yet; firmware work starts in Phase 3.
- The Heart Guard web build bundles only the Roboto font. Glyphs outside it, such as emoji or Sinhala and Tamil script, would fetch fallback fonts from Google Fonts ([L-28](documentation/requirements/research-limitations.md#7-engineering-and-environment)).
- See [PROJECT_STATUS.md](PROJECT_STATUS.md) for all open blockers and user actions.

[Unreleased]: #unreleased
[0.2.0]: #020---2026-12-18
[0.1.0]: #010---2026-12-18
