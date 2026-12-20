# Project status

| | |
|---|---|
| Project | Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge ACS Patients Using Wearable Multi-Modal Physiological Data |
| Student | W.M. Nathumini Pramuditha Jayathilake (CB012526) |
| Status as of | **Sunday 20 December 2026** |
| Version | **Phase 14 healthcare UI/UX redesign (local commits, not pushed)**: Phases 1–13 complete as documented below; Phase 14 redesign of both client applications in §3h. Frozen models and threshold are unchanged. See [CHANGELOG.md](CHANGELOG.md). |
| Next milestones | System demonstration on **Sunday 20 December 2026**, followed by final submission. Demonstrate only executed software/replay results; firmware hardware verification, clinical validation and automated clinical recovery remain out of scope. |

> **Research prototype.** This is not a medical device. The model outputs exposed by the API are experimental MI-proxy classification scores from frozen research models, not clinically validated predictions of post-discharge deterioration. Telemetry is synthetic and ECG replays come from public PTB-XL; no NHK or physical-wearable clinical data is used.

Status labels follow [system-architecture.md](documentation/architecture/system-architecture.md):

- **IMPLEMENTED** means the feature exists and was executed and verified.
- **PLANNED** means the feature is designed but not built.
- **BLOCKED** means it was attempted and stopped by an external dependency.
- **PARTIAL** means a software path is implemented and verified but hardware, clinical or full-scope verification is not.

## 1. Phase progress

| Phase | Scope | State |
|---|---|---|
| 1. Foundation | Environment, structure, Python stack, skeleton apps, backend health, MQTT, dataset acquisition, contracts, automation, documentation | **Complete.** iOS simulator run is blocked (see §4). |
| 2. Data and models | PTB-XL validation, label engineering, patient-separated partitions, preprocessing/SQI, clinical + single-lead feature tables, QA and figures | **Complete (verified)** |
| 3. Device, XAI and alerts | ESP32 firmware, connectivity, SHAP/LIME execution, alerting, symptoms/weights, full dashboard/app screens | **Partial (software paths verified)**: Phase 5 SHAP/LIME executed; Phase 6 APIs; Phase 7 Python simulator implemented and verified; Phase 8 alerts/policy executed. Firmware source compiles with PlatformIO (Phase 13) but upload/hardware verification is pending; dashboard/app screens delivered in Phases 9–10. |
| 4. Evaluation and hardening | Comparative ML training/evaluation, explanation execution, alerting and system evaluation; demonstration; final submission | **Partially complete**: fast-profile training + frozen fold-10 evaluation + figures/report; Phase 7–8 end-to-end demonstration executed locally; extended tuning and robust latency/load benchmark pending. |
| 5. Explainability | SHAP/LIME execution for frozen selected models | **Complete (fast profile)**: actual SHAP/LIME for both pinned models, no retraining; Phase 8 demo SHAP `cache_hit=True`; extended stability/permutation study deferred. |
| 6. Backend integration | Auth, patient/device APIs, C4 telemetry, MQTT subscriber, frozen inference, explanations, clinical workflows, health | **Complete (essential vertical slice, verified)**: 14 focused tests, deterministic demo, full suite green; Phase 7–8 combined 22 passed; async jobs/admin/performance deferred. |
| 7. Wearable simulator and firmware source | Simulated C3/C4 and PTB-XL mV replay, QoS 1 MQTT, identity/dedupe/backfill, modular ESP32 firmware source | **Complete for simulator / PARTIAL for firmware**: scenarios A–E verified, evidence JSONL; firmware compiles for `esp32dev` (Phase 13); no upload or hardware test. |
| 8. Contextual research decisions and demo | Versioned pure policy engine, persistence, contextual routes, explicit stored-ECG inference, MQTT ECG metadata preservation, end-to-end demo | **Complete (executed locally, research/demo scope)**: 8 focused tests, demo transcript and latency observation; no clinical claims, auto recovery or combined probability. |
| 9. Cardio Track | Clinician dashboard on real backend data | **Complete (browser-verified locally)** |
| 10. Heart Guard | Flutter Web patient app on real backend data | **Complete (browser-verified locally)**; native iOS not verified |
| 11. Integration | Demo commands and 22-step workflow | **Complete (executed locally)**: see [DEMO_GUIDE.md](DEMO_GUIDE.md) |
| 12. Testing | Full regression and workflow checks | **Complete**: 11/11 checks, 298 pytest, 13 PHPUnit, 24 Flutter |
| 13. Demo preparation | Fixes, firmware compile, screenshots, demo/viva references | **Complete**: see §3g |
| 14. Healthcare UI/UX redesign | Clinician triage and plain-language patient app; accessibility; evidence | **Complete (verified locally)**: 11/11 checks, 298 pytest, 16 PHPUnit, 30 Flutter; see §3h. No usability participants |

The detailed roadmap is in [system-architecture.md §9](documentation/architecture/system-architecture.md#9-phase-roadmap).

## 2. Component status

| Component | Status | Notes |
|---|---|---|
| Backend API (Flask, `127.0.0.1:5001`) | **IMPLEMENTED (Phase 6 vertical slice)** | JWT auth (login/refresh/logout/me), patients, devices/assignment, C4 telemetry mirror, raw ECG and precomputed-feature inference, SHAP/LIME explanations, alerts/notifications, symptoms/weights, dashboard summary; envelope, structured errors, request IDs, RBAC, patient isolation. |
| Database (SQLite) | **IMPLEMENTED (domain schema)** | ≥14 tables with foreign keys and `PRAGMA foreign_key_check` clean; idempotent telemetry; audit and revoked-token persistence. Local DBs are gitignored. |
| MQTT broker (Mosquitto 2.1.4, `127.0.0.1:1883`) | **IMPLEMENTED (local development)** | Loopback only; QoS 1 publish-subscribe verified (10/10). Authenticated TLS template validated but not in use. |
| MQTT ingestion (dedicated `backend/mqtt_ingest.py`) | **IMPLEMENTED (Phase 6)** | Bounded queue/single DB worker, topic/identity match, registered/assigned-device checks, reconnection, graceful shutdown, no inference in callbacks; verified by broker round-trip test. |
| PTB-XL 1.0.3 acquisition | **IMPLEMENTED** | Metadata and all 21,799 100 Hz records downloaded and SHA-256 verified (43,605 files) |
| ML engine: preprocessing, features, QA and pipeline | **IMPLEMENTED (Phases 2–4 fast profile)** | PTB-XL pipeline + leakage-safe training/evaluation/inference for A/B pathways. `phase4-fast-20261218` frozen and evaluated on sealed fold 10 (actual metrics in `results/metrics/phase4/`). |
| XAI engine (SHAP, LIME) | **IMPLEMENTED (Phase 5 fast profile)** | Actual SHAP/LIME explanations generated for frozen selected clinical XGBoost and wearable Random Forest (validation fold, training-only background). Metrics/figures/manifests in `results/metrics/phase5/`, `results/figures/phase5/`. No model retraining. |
| Early-warning engine | **IMPLEMENTED (Phase 8 research policy)** / clinical validation **PLANNED** | `cardiomon-contextual-research@1.0.0` pure transparent engine + persistence; cooldown update, manual resolution, quality/missing-data findings; no combined clinical risk probability, diagnosis, triage or recovery claim. |
| Cardio Track (Laravel, `127.0.0.1:8000`) | **IMPLEMENTED (Phase 9 clinician dashboard)** | Flask-backed login/logout and protected routes; overview, patients (search, register, edit, device assignment), patient monitoring with polled vitals, real PTB-XL ECG waveform, frozen-model classification, SHAP chart and optional LIME, alerts (acknowledge/resolve/history), devices, research results. Phase 14: review queue, separate API/wearable/signal/freshness indicators, plain-language classification with research detail in disclosures, tabbed research analytics, keyboard and contrast fixes. 16 PHPUnit tests. |
| Heart Guard (Flutter) | **IMPLEMENTED (Phase 10 patient app, web on `localhost:3000`)**; iOS **BLOCKED** | Patient login, home vitals/connectivity, trends and weight history, notifications (read/unread), symptom and weight reporting, profile/wearable, research disclaimer; unavailable readings shown as unavailable. Phase 14: plain-language, large-text redesign for older patients; separate symptom and weight forms; stale/disconnected states; no scores, thresholds or hardware names in patient views. 30 Flutter tests. iOS needs the Xcode first-launch tasks (U1). |
| Wearable firmware (ESP32) | **PARTIAL (source compiles)**; hardware verification **PENDING** | Modular `wearable/firmware/src/`, PubSubClient QoS 0, raw ADC ECG not an inference input. `pio run -e esp32dev` succeeds (RAM 15.4%, flash 64.9%; [BUILD_STATUS.md](wearable/firmware/BUILD_STATUS.md)); board/wiring unconfirmed, no upload/hardware run (U4/U7). |
| Wearable simulator | **IMPLEMENTED (Phase 7)** | Scenarios A–E, paho MQTT QoS 1 to local broker, C4 identity/dedupe, public PTB-XL `ecg_id=3` calibrated mV replay, null/zero preservation and backfill dedupe; evidence JSONL. |
| Contextual routes and stored-ECG inference | **IMPLEMENTED (Phase 8)** | MQTT metadata preserved; explicit stored-ECG route; no inference in MQTT callbacks/worker. |
| Automation and VS Code tasks | **IMPLEMENTED** | `scripts/` and `.vscode/tasks.json`; checker now accepts superseding document versions. |

Versions and responsibilities for each component are in the [component catalogue](documentation/architecture/system-architecture.md#41-component-catalogue).

## 3. Latest verification

**Phase 14 (20 December 2026, 11:43 +0530):** `scripts/run_tests.sh` passed **11/11** checks: **298 pytest** (60% branch coverage), **16 PHPUnit (58 assertions)**, **30 Flutter tests**, `flutter analyze` clean, MQTT 10/10. Flutter Web release build served on :3000. See §3h and the [Phase 14 testing report](documentation/testing/phase14-testing-report.md).

**Phase 13 (19 December 2026, final demonstration preparation):** see §3g. Earlier records follow.

**Phase 9–12 (19 December 2026, 22:33 +0530):** `scripts/run_tests.sh` passed 11/11 checks — **298 pytest tests**, branch coverage **60%**, **13 PHPUnit tests (48 assertions)**, **24 Flutter tests**, `flutter analyze` clean, Flutter Web release build, MQTT 10/10, live backend/Cardio Track/Heart Guard probes. The Phase 11 workflow (seed, both logins, simulator, ECG 3 below / ECG 17 above threshold, contextual alert, SHAP display, symptom and weight submission with clinician visibility, acknowledge/resolve, poor signal, disconnection, restore, patient isolation 401/403) was executed against the running services and inspected in the browser. Earlier record follows.


The latest full run of `scripts/run_tests.sh` passed all checks (2026-12-19, after Phase 7–8 integration; Phase 7/8 changes are local and uncommitted at documentation time):

- 11/11 unified checks passed (ruff lint and format, Pint, `flutter analyze`, Python/PHP/Flutter suites, live probes)
- **295 pytest tests passed in 34.20s**; branch coverage **59%** (full `backend+ml_engine` denominator)
- **5 PHPUnit tests, 19 assertions**: 4 feature tests and the Laravel scaffold example
- **16 Flutter tests** (`flutter analyze` clean)
- MQTT **10/10** QoS 1 messages in order; live backend `healthy`, UI assets 200

Focused suites: **Phase 7 6 passed**; **Phase 8 8 passed**; combined Phase 8 + Phase 6 **22 passed in 14.82s**. The focused Phase 6 suite (`tests/backend/test_phase6.py`) remains **14 passed**. See the [Phase 6 testing report](documentation/testing/phase6-testing-report.md) and `documentation/evidence/phase6/run_tests_summary.txt`; Phase 7/8 evidence is linked in §3e–3f.

Phase 4 fast-profile experiment (`phase4-fast-20261218`) was executed with authorised gate, frozen manifest/checksums, and sealed fold-10 evaluation. Actual held-out results are recorded in `results/metrics/phase4/heldout_test_results.csv` and summarised in `documentation/testing/phase4-testing-report.md`.

The results, commands and timings are in the [Phase 2–3 testing report](documentation/testing/phase2-phase3-testing-report.md#2-results-summary). The earlier [Phase 1 testing report](documentation/testing/phase1-testing-report.md#3-summary-of-the-final-run) remains the historical record; its Phase 1 acceptance criteria were all met except the native iOS run, which is blocked, with Flutter Web as the verified fallback.

Security checks:

- All four services listen on `127.0.0.1` only and are unreachable from the LAN address.
- `composer audit`, `npm audit` and `pip-audit` (165 pinned packages) report no known vulnerabilities.
- A Chrome network log of both user interfaces shows no third-party requests. Every request goes to the local services ([`ui_network_check.txt`](documentation/evidence/phase1/ui_network_check.txt)). Glyphs outside the bundled Roboto font would still fetch Google fallback fonts ([L-28](documentation/requirements/research-limitations.md#7-engineering-and-environment)).
- Git: all 26 sensitive or generated paths checked are ignored. A scan of the staged content found no secrets, personal paths or LAN addresses. The Phase 1 evidence records the then-local-only repository; an `origin` remote is now configured (see U6). Nothing is pushed without explicit approval. ([testing report §9](documentation/testing/phase1-testing-report.md#9-git-repository-verification))

## 3a. Phase 2–3 recovery status (18 December 2026)

Verified after the Copilot interruption: processed PTB-XL v1 outputs are complete (baseline + morphology 88/88 chunks, 21,799/21,799 records, 0 failures). Primary cohort: 19,920 records / 17,531 patients (MI 4,132; non-MI 15,788); train 15,901 / validation 2,009 / test 2,010; 0 patient overlap. Pathway A has 397 features and Pathway B 45 features; both ML-ready tables have 19,920 rows. No raw data redownload or full reprocessing was performed.

## 3b. Phase 4 fast-profile execution status (18–19 December 2026)

- Training authorised and gate passed (`config/phase4_readiness.json`, evidence `documentation/evidence/phase2-phase3/training_authorisation_gate.txt`).
- Executed `phase4-fast-20261218` (bounded fast profile): 8 primary models + 2 dummy baselines per pathway, grouped CV on folds 1–8, threshold/calibration selection on fold 9, frozen manifest/checksum, then one sealed fold-10 evaluation.
- Actual held-out results (research proxy only): clinical Pathway A best XGBoost ROC-AUC 0.9588 / recall 0.8502 / specificity 0.9160; wearable Pathway B best-by-validation Random Forest ROC-AUC 0.8260 / recall 0.8116 / specificity 0.6685 (XGBoost slightly higher test ROC-AUC 0.8314 but was not selected because selection was frozen before test). No wearable primary model met ROC-AUC>=0.85.
- Artifacts: `results/metrics/phase4/`, `results/figures/phase4/`, `documentation/evidence/phase4-research-results.md`, explainability readiness under `results/experiments/phase4-fast-20261218/explainability/`. Model binaries are gitignored.
- Not done: extended-profile tuning, SHAP/LIME extended stability/permutation study, backend/UI explanation integration, wearable simulator/firmware, NHK clinical validation, end-to-end latency claim.

## 3c. Phase 5 explainability status (19 December 2026)

- Executed fast-profile SHAP/LIME for frozen selected models only (`A_multilead__xgboost__v1`, `B_single_lead__random_forest__v1`); no retraining, no threshold changes.
- SHAP: TreeSHAP interventional, probability output space, training-only background (100), validation evaluation (150). Additivity max abs error 1.56e-07 (clinical) / 2.52e-05 (wearable).
- LIME: Tabular LIME, 500 perturbations, 6 cases/model. Local surrogate fidelity poor for clinical (mean abs error 0.681) and moderate for wearable (0.322); treat as directional local evidence.
- Agreement/stability/latency measured (see `results/metrics/phase5/`). SHAP single-explanation mean 9.6 ms clinical / 94.7 ms wearable; LIME 81.9 ms / 30.4 ms (explanation only, not end-to-end alert latency).
- Artifacts: `results/metrics/phase5/*`, `results/figures/phase5/*`, `results/experiments/phase5/explainability_manifest.json`, report `documentation/evidence/phase5-research-results.md`.

## 3d. Phase 6 backend integration status (19 December 2026)

- Essential vertical slice complete and verified: JWT auth/RBAC and patient isolation; patient/device registration and assignment; C4 telemetry validation with null/zero preservation and idempotence; dedicated MQTT subscriber with reconnection, bounded queue and safe sessions; raw PTB-XL mV replay through the frozen Phase 3 pipeline; precomputed-feature research pathway; SHAP (primary)/LIME (secondary) endpoints; alerts, symptoms, weights and dashboard summary; health with non-critical `frozen_models` check.
- Explicit model contract: only `A_multilead__xgboost__v1` (397 features) and `B_single_lead__random_forest__v1` (45 features), schema `1.0.0`; manifest SHA-256 sidecar and per-artifact/schema checksums verified before load; exact feature names/order required; no feature-count inference and no threshold changes.
- C4 identity is the internal registered-device UUID; `(device_id, boot_id, stream, seq)` is unique; unregistered/unassigned devices rejected; MQTT callbacks perform no inference.
- Evidence: 14 focused tests, demo `PHASE 6 DEMO PASSED`, live health `healthy` with `frozen_models` up, full suite 280 passed / 58% coverage, PHPUnit 5/19, Flutter 15, MQTT 10/10. See [Phase 6 architecture](documentation/architecture/phase6-backend-integration.md), [testing report](documentation/testing/phase6-testing-report.md), [development log](documentation/evidence/phase6-development-log.md) and [research results](documentation/evidence/phase6-research-results.md).
- Deferred: optional async explanation jobs, Flask-Migrate, Redis/Celery, expanded admin tooling and performance work. No retraining and no Phase 1–5 artefact was deleted or regenerated.

## 3e. Phase 7 wearable simulator and firmware source status (19 December 2026)

- Python wearable simulator implemented and verified: scenarios A–E publish C3/C4 envelopes over paho MQTT QoS 1 to the local broker, with C4 identity/dedupe, explicit provenance, null/zero preservation and JSONL evidence. No raw ECG waveform bytes are sent in simulated telemetry.
- Public PTB-XL `ecg_id=3` replay is calibrated mV (1000x12 / 100 Hz / Lead II); backfill publishes 3 rows, deduped on ingestion.
- Firmware source is modular under `wearable/firmware/src/` with PubSubClient QoS 0. Compile, upload and hardware checks were **not** executed (no PlatformIO/Arduino CLI, no confirmed board/wiring); raw ADC ECG is not an inference input.
- Evidence: `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl`, `run_tests_summary.txt`; 6 focused Phase 7 tests passed. Limitation updates: [L-14, L-34, L-44, L-45](documentation/requirements/research-limitations.md).

## 3f. Phase 8 contextual research and demo status (19 December 2026)

- Implemented and executed locally: `cardiomon-contextual-research@1.0.0` (pure transparent engine), contextual persistence service and routes, explicit stored-ECG inference route, and MQTT ECG metadata preservation. No inference in MQTT callbacks or the ingestion worker.
- Safety semantics: poor ECG quality → `ECG_SIGNAL_INSUFFICIENT` with no inference; missing physiology → `PHYSIOLOGICAL_DATA_MISSING`/`SENSOR_DISCONNECTED` as separate findings; repeated events update the active alert within cooldown; manual resolution is recorded.
- Explicit non-claims: no combined clinical risk probability, no diagnosis, no emergency triage and no clinical/automatic recovery claim. Frozen models are unchanged: `B_single_lead__random_forest__v1` threshold `0.15085023184503468`; `A_multilead__xgboost__v1` unchanged. No retraining, redownload, feature-extraction re-run or threshold change.
- End-to-end demo passed: `ecg_id=3` score `0.13908850177418533` (below threshold, class 0); `ecg_id=17` score `0.2746845245952815` (above threshold, class 1); SHAP `cache_hit=True`; alert transitions `['created','acknowledged','resolved_manually']`; backfill 3 deduped rows.
- Evidence paths: `documentation/evidence/phase7_phase8/demo_transcript.txt`, `demo_latency.json` (single n=1 observation, not a benchmark), `sim_a_evidence.jsonl`, `run_tests_summary.txt`. Eight focused Phase 8 tests and 22 combined Phase 8+6 tests passed. Phase 7/8 software work was complete locally but **not committed** at documentation time; no push was performed.

## 3g. Phase 13 final demonstration preparation (19 December 2026)

- Simulator warm-up "HR 0" investigated: the 0 came from a test fixture that published to the live demo device. The test now uses an isolated device ID (regression test added, commit `5720c12`). Missing readings are stored as `null` and shown as unavailable in both apps.
- Cardio Track LIME table showed "Unavailable mV" for feature conditions. Fixed in the Blade view, with a PHPUnit test added.
- Heart Guard refresh logout: deferred. Tokens are held in memory only. A safe persistent session needs an httpOnly SameSite refresh cookie with CSRF protection on the Flask API, which is too large a change before the demonstration.
- Firmware: first PlatformIO compile failed (toolchain `config.h` collision, ArduinoJson v7 and PubSubClient 2.8 API errors). After the fixes, `pio run -e esp32dev` succeeds. Compile only; not flashed or hardware-tested ([BUILD_STATUS.md](wearable/firmware/BUILD_STATUS.md)).
- Genuine browser screenshots of both apps: [documentation/evidence/phase13/screenshots/](documentation/evidence/phase13/screenshots/README.md).
- New references: [DEMO_REFERENCE.md](DEMO_REFERENCE.md), [VIVA_PREPARATION.md](VIVA_PREPARATION.md), and the encrypted backup script `scripts/backup_project.sh` ([DEMO_GUIDE.md §5](DEMO_GUIDE.md)).

## 3h. Phase 14 healthcare UI/UX redesign (20 December 2026)

- Rollback point: tag `phase13-pre-phase14-checkpoint`. Cardio Track redesign is commit `f0ee8be`; Heart Guard, accessibility fixes and documentation are in the following Phase 14 commits.
- Presentation only. Flask API, database, MQTT, RBAC, frozen models and threshold `0.15085023184503468` are unchanged; the 298 backend tests still pass.
- Cardio Track:
  - Prioritised review queue and KPI tiles.
  - Separate API, wearable, signal-quality and freshness indicators.
  - Plain-language experimental classification with top SHAP factors; SHAP, LIME and metadata in keyboard-operable disclosures.
  - Alert workflow steps with required notes for manual ECG resolution, and an audit trail.
  - Tabbed research analytics.
  - Skip link, focus outlines, ARIA tabs; contrast fixes (teal-700 buttons, slate-500 secondary text).
- Heart Guard:
  - Plain-language home for older and non-technical patients, with large reading cards.
  - Wearable and battery card; stale, disconnected, unavailable and error states.
  - Separate symptom and weight forms whose confirmations say the information "may not have been reviewed yet".
  - Larger trend charts.
  - No model names, scores, thresholds, SHAP values or hardware part names by default (tested); no "healthy" or "safe" wording (tested).
- Defects found and fixed: null-id crash, 200% text overflow, disconnected device shown as connected, tablet grid wrap, two contrast failures, capture-script lint.
- Evidence: [design rationale](documentation/design/phase14-ui-ux-design-rationale.md), [personas and journeys](documentation/design/phase14-personas-and-journeys.md) (design assumptions), [usability checklist](documentation/design/phase14-usability-evaluation-checklist.md) (developer self-check), [before/after comparison](documentation/design/phase14-before-after-comparison.md), [accessibility assessment](documentation/design/phase14-accessibility-assessment.md) (not a formal audit), screenshots in `documentation/evidence/phase14/screenshots/`.
- Not done: usability testing with real users, screen-reader testing, native iOS, Heart Guard session persistence across refresh, data exports, user-management UI.

## 4. Open blockers and user actions

| ID | Item | Impact | Action required (owner) |
|---|---|---|---|
| U1 | Xcode first-launch tasks and the iOS platform are not installed | Native iOS build and simulator run blocked | Run `sudo xcodebuild -runFirstLaunch`, then `xcodebuild -downloadPlatform iOS` (administrator password and a large download). Then rerun `flutter build ios --simulator`. (Student) |
| U2 | FileVault is Off | Acceptable for public PTB-XL data, not for identifiable data | Enable FileVault before any identifiable data (for example from National Hospital Kandy) is stored on this Mac. (Student) |
| U3 | Research objectives use working wording | Traceability must match the approved proposal | Replace the RO1–RO5 working definitions in [system-architecture.md §2](documentation/architecture/system-architecture.md) and the [RTM](documentation/requirements/requirements-traceability-matrix.md) with the proposal wording. (Student) |
| U4 | ESP32 board variant and wiring not confirmed; ESP32 core not installed | Firmware cannot be uploaded or bench-tested (compiles for generic `esp32dev` since Phase 13) | Confirm the exact ESP32 board and wiring. Then add the Espressif board-manager URL `https://espressif.github.io/arduino-esp32/package_esp32_index.json` and install the `esp32:esp32` core. Bench testing only; no human-connected testing without safety verification and ethics approval. (Student, then development) |
| U5 | National Hospital Kandy data pending | Local clinical evaluation not possible | Await data access and ethics approval. NHK data is not assumed or simulated anywhere. (Student and supervisor) |
| U6 | `origin` remote is configured, but no push approval has been given | Off-machine backup exists only after an explicit push; at documentation time local `main` was 3 commits ahead of `origin/main`, 0 behind | Do **not** push without the student's explicit approval. If a push is approved, confirm the remote's privacy/access settings first. (Student) |
| U7 | Confirmed hardware absent (Phase 7; workspace-local PlatformIO toolchain installed in Phase 13) | ESP32 upload, ADC capture and Wi-Fi/backfill bench tests cannot be executed; PubSubClient firmware is QoS 0 and raw ADC is not inference input | Confirm the board variant and wiring; install PlatformIO/Espressif core or Arduino CLI; compile, upload and run bench-only tests. No human-connected testing without safety verification/ethics approval. (Student, then development) |
| U8 | No software licence chosen | Reuse terms undefined | Choose a licence or keep the repository access-controlled. (Student) |
| U9 | `/opt/homebrew/sbin` not on the login `PATH` | `mosquitto` is not found in a new terminal; the project scripts add it automatically | Optional: add it to the shell profile. (Student) |

Not blockers:

- `flutter doctor` reports the Android toolchain as missing. Android is outside the project scope.
- `cardio-track/AGENTS.md` and `CLAUDE.md` come from the Laravel installer. They recommend Laravel Boost, which is deliberately not installed ([TDR-023](documentation/architecture/technical-decision-records.md)).

## 5. Schedule risk

The demonstration is scheduled for **20 December 2026**, followed by final submission. Phases 1–6 and the Phase 7 software simulator are complete/verified as documented; Phase 8 contextual research and end-to-end demo were executed locally on 19 December 2026 but were not committed at documentation time. Present only executed results: PTB-XL proxy metrics, frozen manifest/checksum, labelled synthetic telemetry, PTB-XL mV replay with frozen inference and SHAP, contextual policy decisions, and the single local latency observation. Do **not** present post-discharge ACS prediction, wearable diagnostic accuracy, NHK/clinical validation, physical-device/firmware latency, robust end-to-end latency benchmarking, clinical recovery or diagnosis as completed.

Demonstration paths verified locally:

1. synthetic telemetry (C4) → QoS 1 MQTT → dedicated subscriber → SQLite → Cardio Track/API summary;
2. public PTB-XL mV replay → Phase 3 preprocessing/features → frozen wearable model → genuine SHAP (`cache_hit=True`) → explicit stored-ECG route and patient/clinician access checks;
3. contextual policy findings → versioned alert persistence (`created → acknowledged → resolved_manually`), including no-inference on insufficient ECG and separate missing-physiology findings.

Still planned after the demonstration/final submission: firmware upload and bench verification (compile done in Phase 13), Heart Guard secure session persistence, clinical validation and NHK data access, extended tuning/stability study and robust latency/load benchmarking.

## 6. Where to find things

- [Documentation index](documentation/README.md)
- [Installation guide](documentation/user-guide/installation-guide.md)
- [Overall development log](documentation/evidence/development-log.md)
- [Phase 6 architecture](documentation/architecture/phase6-backend-integration.md), [testing report](documentation/testing/phase6-testing-report.md), [development log](documentation/evidence/phase6-development-log.md), [research results](documentation/evidence/phase6-research-results.md) and [raw evidence](documentation/evidence/phase6/)
- [Phase 7/8 demo transcript](documentation/evidence/phase7_phase8/demo_transcript.txt), [latency observation](documentation/evidence/phase7_phase8/demo_latency.json), [simulator evidence](documentation/evidence/phase7_phase8/sim_a_evidence.jsonl) and [test summary](documentation/evidence/phase7_phase8/run_tests_summary.txt)
- [Research limitations v1.2](documentation/requirements/research-limitations.md); [RTM v1.3](documentation/requirements/requirements-traceability-matrix.md)
