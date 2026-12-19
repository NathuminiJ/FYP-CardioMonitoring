# Project status

| | |
|---|---|
| Project | Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge ACS Patients Using Wearable Multi-Modal Physiological Data |
| Student | W.M. Nathumini Pramuditha Jayathilake (CB012526) |
| Status as of | **Saturday 19 December 2026** |
| Version | **Phase 6 backend integration (local completion commit)**: Phase 1–5 complete/verified through their fast profiles; frozen Phase 4 models and Phase 5 SHAP/LIME explanations now reachable through the Flask/SQLite API. See [CHANGELOG.md](CHANGELOG.md). |
| Next milestones | System demonstration on **Sunday 20 December 2026**. Extended optimisation, early-warning rules, wearable simulator/firmware and final submission in the following week. |

> **Research prototype.** This is not a medical device. The model outputs exposed by the API are experimental MI-proxy classification scores from frozen research models, not clinically validated predictions of post-discharge deterioration. Telemetry is synthetic and ECG replays come from public PTB-XL; no NHK or physical-wearable clinical data is used.

Status labels follow [system-architecture.md](documentation/architecture/system-architecture.md):

- **IMPLEMENTED** means the feature exists and was executed and verified.
- **PLANNED** means the feature is designed but not built.
- **BLOCKED** means it was attempted and stopped by an external dependency.

## 1. Phase progress

| Phase | Scope | State |
|---|---|---|
| 1. Foundation | Environment, structure, Python stack, skeleton apps, backend health, MQTT, dataset acquisition, contracts, automation, documentation | **Complete.** iOS simulator run is blocked (see §4). |
| 2. Data and models | PTB-XL validation, label engineering, patient-separated partitions, preprocessing/SQI, clinical + single-lead feature tables, QA and figures | **Complete (verified)** |
| 3. Device, XAI and alerts | ESP32 firmware, connectivity, SHAP/LIME execution, alerting, symptoms/weights, full dashboard/app screens | Partial (Phase 5 SHAP/LIME executed; Phase 6 backend APIs for alerts/symptoms/weights done, UI integration and early-warning rules still pending; firmware/simulator not implemented) |
| 4. Evaluation and hardening | Comparative ML training/evaluation, explanation execution, alerting and system evaluation; demonstration; final submission | **Partially complete**: fast-profile training + frozen fold-10 evaluation + figures/report done; extended tuning pending |
| 5. Explainability | SHAP/LIME execution for frozen selected models | **Complete (fast profile)**: actual SHAP/LIME for both pinned models, no retraining; stability/permutation study deferred |
| 6. Backend integration | Auth, patient/device APIs, C4 telemetry, MQTT subscriber, frozen inference, explanations, clinical workflows, health | **Complete (essential vertical slice, verified)**: 14 focused tests, deterministic demo, full suite green; async jobs/admin/performance deferred |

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
| Early-warning engine | PLANNED (Phase 3) | Alert contract C10 specified |
| Cardio Track (Laravel, `127.0.0.1:8000`) | **IMPLEMENTED (skeleton)** | System-status page with live backend health and a Chart.js chart. Clinical features are planned. |
| Heart Guard (Flutter) | **IMPLEMENTED (skeleton, web on `localhost:3000`)**; iOS **BLOCKED** | System-status screen with live backend health. iOS needs the Xcode first-launch tasks (U1). |
| Wearable firmware (ESP32) | PLANNED (Phase 3) | ESP32 Arduino core not installed; board variant and wiring not yet confirmed (U4) |
| Wearable simulator | PLANNED (Phase 2) | |
| Automation and VS Code tasks | **IMPLEMENTED** | `scripts/` and `.vscode/tasks.json` |

Versions and responsibilities for each component are in the [component catalogue](documentation/architecture/system-architecture.md#41-component-catalogue).

## 3. Latest verification

The latest full run of `scripts/run_tests.sh` passed all checks (2026-12-19, final run after the health/settings/bootstrap edits):

- ruff lint and format (all 180 files formatted)
- **280 pytest tests**; full `backend+ml_engine` branch coverage **58%** (broader denominator including Phase 4 orchestration/report/figure scripts)
- Pint
- **5 PHPUnit tests, 19 assertions**: 4 feature tests and the Laravel scaffold example
- `flutter analyze` (no issues)
- **15 Flutter tests**
- live probes of the backend (`healthy`, including `frozen_models`), dashboard, web app and MQTT (**10/10** QoS 1 messages, in order)

The focused Phase 6 suite (`tests/backend/test_phase6.py`) is **14 passed**. See the [Phase 6 testing report](documentation/testing/phase6-testing-report.md) and the committed evidence excerpt `documentation/evidence/phase6/run_tests_summary.txt`.

Phase 4 fast-profile experiment (`phase4-fast-20261218`) was executed with authorised gate, frozen manifest/checksums, and sealed fold-10 evaluation. Actual held-out results are recorded in `results/metrics/phase4/heldout_test_results.csv` and summarised in `documentation/testing/phase4-testing-report.md`.

The results, commands and timings are in the [Phase 2–3 testing report](documentation/testing/phase2-phase3-testing-report.md#2-results-summary). The earlier [Phase 1 testing report](documentation/testing/phase1-testing-report.md#3-summary-of-the-final-run) remains the historical record; its Phase 1 acceptance criteria were all met except the native iOS run, which is blocked, with Flutter Web as the verified fallback.

Security checks:

- All four services listen on `127.0.0.1` only and are unreachable from the LAN address.
- `composer audit`, `npm audit` and `pip-audit` (165 pinned packages) report no known vulnerabilities.
- A Chrome network log of both user interfaces shows no third-party requests. Every request goes to the local services ([`ui_network_check.txt`](documentation/evidence/phase1/ui_network_check.txt)). Glyphs outside the bundled Roboto font would still fetch Google fallback fonts ([L-28](documentation/requirements/research-limitations.md#7-engineering-and-environment)).
- Git: all 26 sensitive or generated paths checked are ignored. A scan of the staged content found no secrets, personal paths or LAN addresses. The repository is local only; there is no remote ([testing report §9](documentation/testing/phase1-testing-report.md#9-git-repository-verification)).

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

## 4. Open blockers and user actions

| ID | Item | Impact | Action required (owner) |
|---|---|---|---|
| U1 | Xcode first-launch tasks and the iOS platform are not installed | Native iOS build and simulator run blocked | Run `sudo xcodebuild -runFirstLaunch`, then `xcodebuild -downloadPlatform iOS` (administrator password and a large download). Then rerun `flutter build ios --simulator`. (Student) |
| U2 | FileVault is Off | Acceptable for public PTB-XL data, not for identifiable data | Enable FileVault before any identifiable data (for example from National Hospital Kandy) is stored on this Mac. (Student) |
| U3 | Research objectives use working wording | Traceability must match the approved proposal | Replace the RO1–RO5 working definitions in [system-architecture.md §2](documentation/architecture/system-architecture.md) and the [RTM](documentation/requirements/requirements-traceability-matrix.md) with the proposal wording. (Student) |
| U4 | ESP32 board variant and wiring not confirmed; ESP32 core not installed | Firmware cannot be compiled (Phase 3) | Confirm the exact ESP32 board and wiring. Then add the Espressif board-manager URL `https://espressif.github.io/arduino-esp32/package_esp32_index.json` and install the `esp32:esp32` core. Bench testing only; no human-connected testing without safety verification and ethics approval. (Student, then development) |
| U5 | National Hospital Kandy data pending | Local clinical evaluation not possible | Await data access and ethics approval. NHK data is not assumed or simulated anywhere. (Student and supervisor) |
| U6 | No Git remote is configured | No off-machine backup of the code | Create a **private** remote if wanted. Nothing is pushed without the student's explicit approval. (Student) |
| U7 | No software licence chosen | Reuse terms undefined | Choose a licence or keep the code private. (Student) |
| U8 | `/opt/homebrew/sbin` not on the login `PATH` | `mosquitto` is not found in a new terminal; the project scripts add it automatically | Optional: add it to the shell profile. (Student) |

Not blockers:

- `flutter doctor` reports the Android toolchain as missing. Android is outside the project scope.
- `cardio-track/AGENTS.md` and `CLAUDE.md` come from the Laravel installer. They recommend Laravel Boost, which is deliberately not installed ([TDR-023](documentation/architecture/technical-decision-records.md)).

## 5. Schedule risk

The demonstration is close. Phase 4 fast-profile ML training/evaluation, Phase 5 SHAP/LIME for the frozen models and the Phase 6 backend vertical slice are complete. For the demonstration, present only executed results: PTB-XL proxy metrics, frozen manifest/checksum, figures, the frozen model inference with a genuine SHAP explanation, labelled synthetic telemetry through MQTT, and measured local processing latencies. Do **not** present post-discharge ACS prediction, wearable diagnostic accuracy, NHK/clinical validation, physical-device latency, or end-to-end alert latency as completed.

Demonstration path verified locally:

1. synthetic telemetry (C4) → MQTT → dedicated subscriber → SQLite → Cardio Track/API summary;
2. real PTB-XL mV replay → Phase 3 preprocessing/features → frozen wearable model → genuine SHAP explanation → patient/clinician access checks.

Still planned after the demonstration: wearable simulator/firmware, early-warning rules and false-positive suppression, extended tuning/stability study, and NHK clinical validation.

## 6. Where to find things

- [Documentation index](documentation/README.md)
- [Installation guide](documentation/user-guide/installation-guide.md)
- [Overall development log](documentation/evidence/development-log.md)
- [Phase 6 architecture](documentation/architecture/phase6-backend-integration.md), [testing report](documentation/testing/phase6-testing-report.md), [development log](documentation/evidence/phase6-development-log.md), [research results](documentation/evidence/phase6-research-results.md) and [raw evidence](documentation/evidence/phase6/)
- [Research limitations](documentation/requirements/research-limitations.md)
