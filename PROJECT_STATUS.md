# Project status

| | |
|---|---|
| Project | Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge ACS Patients Using Wearable Multi-Modal Physiological Data |
| Student | W.M. Nathumini Pramuditha Jayathilake (CB012526) |
| Status as of | **Friday 18 December 2026** |
| Version | **0.2.0**: Phase 1 complete; Phase 2–3 PTB-XL data/preprocessing/feature pipeline recovered, verified and documented. See [CHANGELOG.md](CHANGELOG.md). |
| Next milestones | System demonstration on **Sunday 20 December 2026**. Optimisation, advanced evaluation and final submission in the following week. |

> **Research prototype.** This is not a medical device. No clinical, machine-learning or explanation functionality exists yet. Future model outputs will be experimental classification scores, not clinically validated predictions of post-discharge deterioration.

Status labels follow [system-architecture.md](documentation/architecture/system-architecture.md):

- **IMPLEMENTED** means the feature exists and was executed and verified.
- **PLANNED** means the feature is designed but not built.
- **BLOCKED** means it was attempted and stopped by an external dependency.

## 1. Phase progress

| Phase | Scope | State |
|---|---|---|
| 1. Foundation | Environment, structure, Python stack, skeleton apps, backend health, MQTT, dataset acquisition, contracts, automation, documentation | **Complete.** iOS simulator run is blocked (see §4). |
| 2. Data and models | PTB-XL validation, label engineering, patient-separated partitions, preprocessing/SQI, clinical + single-lead feature tables, QA and figures | **Complete (verified)**; model training, backend domain APIs and simulator remain Phase 4/planned |
| 3. Device, XAI and alerts | ESP32 firmware, connectivity, SHAP/LIME, alerting, symptoms/weights, full dashboard/app screens | Planned (firmware/simulator not implemented) |
| 4. Evaluation and hardening | Model, explanation, alerting and system evaluation; demonstration; final submission | Planned |

The detailed roadmap is in [system-architecture.md §9](documentation/architecture/system-architecture.md#9-phase-roadmap).

## 2. Component status

| Component | Status | Notes |
|---|---|---|
| Backend API (Flask, `127.0.0.1:5001`) | **IMPLEMENTED (foundation)** | `GET /api/v1/health` with real database and broker checks; response envelope, structured errors, security headers. Domain endpoints are planned. |
| Database (SQLite) | **IMPLEMENTED (connectivity only)** | No domain tables yet |
| MQTT broker (Mosquitto 2.1.4, `127.0.0.1:1883`) | **IMPLEMENTED (local development)** | Loopback only; QoS 1 publish-subscribe verified. Authenticated TLS template validated but not in use. |
| PTB-XL 1.0.3 acquisition | **IMPLEMENTED** | Metadata and all 21,799 100 Hz records downloaded and SHA-256 verified (43,605 files) |
| ML engine: preprocessing, features, QA and pipeline | **IMPLEMENTED (Phases 2–3; verified)** | PTB-XL validation, labels/splits, filtering/SQI/R-peaks, 397-feature multi-lead and 45-feature single-lead tables, QA/figures; model training/evaluation deferred to Phase 4 |
| XAI engine (SHAP, LIME) | PLANNED (Phase 3–4) | Libraries installed and import-verified |
| Early-warning engine | PLANNED (Phase 3) | Alert contract C10 specified |
| Cardio Track (Laravel, `127.0.0.1:8000`) | **IMPLEMENTED (skeleton)** | System-status page with live backend health and a Chart.js chart. Clinical features are planned. |
| Heart Guard (Flutter) | **IMPLEMENTED (skeleton, web on `localhost:3000`)**; iOS **BLOCKED** | System-status screen with live backend health. iOS needs the Xcode first-launch tasks (U1). |
| Wearable firmware (ESP32) | PLANNED (Phase 3) | ESP32 Arduino core not installed; board variant and wiring not yet confirmed (U4) |
| Wearable simulator | PLANNED (Phase 2) | |
| Automation and VS Code tasks | **IMPLEMENTED** | `scripts/` and `.vscode/tasks.json` |

Versions and responsibilities for each component are in the [component catalogue](documentation/architecture/system-architecture.md#41-component-catalogue).

## 3. Latest verification

The latest full run of `scripts/run_tests.sh` passed all checks:

- ruff lint and format
- **244 pytest tests**; full `backend+ml_engine` branch coverage 57%, targeted critical-module coverage 89%
- Pint
- **5 PHPUnit tests**: 4 feature tests and the Laravel scaffold example
- `flutter analyze`
- **15 Flutter tests**
- live probes of the backend, dashboard, web app and MQTT
- read-only **Phase 4 readiness gate**: all checks pass with `run_training=false`; no model was trained

The results, commands and timings are in the [Phase 2–3 testing report](documentation/testing/phase2-phase3-testing-report.md#2-results-summary). The earlier [Phase 1 testing report](documentation/testing/phase1-testing-report.md#3-summary-of-the-final-run) remains the historical record; its Phase 1 acceptance criteria were all met except the native iOS run, which is blocked, with Flutter Web as the verified fallback.

Security checks:

- All four services listen on `127.0.0.1` only and are unreachable from the LAN address.
- `composer audit`, `npm audit` and `pip-audit` (165 pinned packages) report no known vulnerabilities.
- A Chrome network log of both user interfaces shows no third-party requests. Every request goes to the local services ([`ui_network_check.txt`](documentation/evidence/phase1/ui_network_check.txt)). Glyphs outside the bundled Roboto font would still fetch Google fallback fonts ([L-28](documentation/requirements/research-limitations.md#7-engineering-and-environment)).
- Git: all 26 sensitive or generated paths checked are ignored. A scan of the staged content found no secrets, personal paths or LAN addresses. The repository is local only; there is no remote ([testing report §9](documentation/testing/phase1-testing-report.md#9-git-repository-verification)).

## 3a. Phase 2–3 recovery status (18 December 2026)

Verified after the Copilot interruption: processed PTB-XL v1 outputs are complete (baseline + morphology 88/88 chunks, 21,799/21,799 records, 0 failures). Primary cohort: 19,920 records / 17,531 patients (MI 4,132; non-MI 15,788); train 15,901 / validation 2,009 / test 2,010; 0 patient overlap. Pathway A has 397 features and Pathway B 45 features; both ML-ready tables have 19,920 rows. Full regression suite passes: 244 pytest + 5 PHPUnit + 15 Flutter + integration checks. Full `backend+ml_engine` branch coverage is 57% (broader denominator after Phase 2/3 code expansion); targeted critical-module coverage is 89% (see phase2-phase3 testing report). Research limitations updated to v1.1; Phase 2–3 testing report, targeted coverage log, OpenCode handover audit and [Phase 4 readiness gate](config/phase4_readiness.json) added. No raw data redownload or full reprocessing was performed. Model training and firmware were not started.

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

The demonstration is two days away; Phases 2–3 are now complete and the Phase 4 model/XAI/device work has not started. Advisory recommendation: prioritise one honest end-to-end slice for the demonstration. Every source in it must be labelled with its real `data_origin`; nothing should be presented as a real patient reading or a validated prediction.

1. Simulator (C3–C5) → MQTT → backend ingestion and storage → Cardio Track live chart.
2. One baseline model on PTB-XL with the recommended patient-level folds (train 1–8, validation 9, test 10), with real metrics and a genuine SHAP explanation of a test-set prediction.

The remaining features can then be completed and evaluated in the following week.

## 6. Where to find things

- [Documentation index](documentation/README.md)
- [Installation guide](documentation/user-guide/installation-guide.md)
- [Development log](documentation/evidence/development-log.md)
- [Research limitations](documentation/requirements/research-limitations.md)
