# FYP-CardioMonitoring

**Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge Acute Coronary Syndrome (ACS) Patients Using Wearable Multi-Modal Physiological Data**

BSc (Hons) Computer Science final-year research project.
W.M. Nathumini Pramuditha Jayathilake (CB012526), University of Staffordshire / APIIT Sri Lanka.

> [!IMPORTANT]
> **This is a research prototype, not a medical device.** It has no regulatory approval and must not be used for diagnosis, treatment or patient monitoring.
>
> - Risk scores in later phases will be *experimental classification outputs* from models trained on retrospective public ECG data. They are not clinically validated probabilities of future deterioration.
> - Classifying myocardial infarction on PTB-XL is not validated prediction of post-discharge ACS deterioration.
> - The repository contains **no patient data**.
> - The wearable hardware is bench-tested only. It will not be connected to a person without electrical-safety verification and ethics approval.

## Current status

**Phase 1 (foundation and environment set-up) was completed on 18 December 2026, version 0.1.0.** The foundation runs end to end, but no clinical or ML functionality exists yet.

- Each component has a working skeleton.
- The local services start with one command and report live health.
- The PTB-XL dataset has been downloaded and verified.
- Automated checks run across every component.

For details see [PROJECT_STATUS.md](PROJECT_STATUS.md) and the [Phase 1 testing report](documentation/testing/phase1-testing-report.md).

| Component | Directory | Implemented and verified in Phase 1 | Planned |
|---|---|---|---|
| Backend API (Python 3.11, Flask) | [`backend/`](backend/) | Application factory and validated configuration. `GET /api/v1/health` with real database and MQTT-broker checks. Standard JSON response envelope and error responses. Security headers, CORS allow-list, JWT error handling. | Authentication and role-based access, patients, devices, telemetry ingestion, inference, explanations, alerts, symptoms, weight, audit log (Phases 2–3) |
| ML engine | [`ml_engine/`](ml_engine/) | Resumable PTB-XL 1.0.3 acquisition and verification, with provenance. ML and XAI libraries installed and smoke-tested on synthetic data. | Preprocessing, features, single-lead pathway; Logistic Regression, Random Forest, XGBoost and MLP models; evaluation (Phase 2) |
| Explainable AI | `ml_engine/explainability/` | SHAP 0.51.0 and LIME 0.2.0.1 installed; explanation contracts specified | Global and local explanations (Phase 3); agreement, stability and latency evaluation (Phase 4) |
| Early-warning engine | backend service (planned) | Alert, signal-quality and missing-data contracts specified | Implementation (Phase 3) |
| Cardio Track clinician dashboard (Laravel 13, Blade, Chart.js) | [`cardio-track/`](cardio-track/) | Laravel application. A system-status page that shows **live** backend health and charts health-check latency with Chart.js. | Clinician features (Phases 2–3) |
| Heart Guard patient app (Flutter) | [`heart_guard/`](heart_guard/) | Flutter application. A system-status screen that shows **live** backend health and charts health-check latency. Web build verified. | Patient features (Phases 2–3). Native iOS is blocked pending Xcode set-up (see [PROJECT_STATUS.md](PROJECT_STATUS.md)). |
| MQTT (Eclipse Mosquitto) | [`infrastructure/mqtt/`](infrastructure/mqtt/) | Loopback-only development broker. Verified publish-subscribe. Topic conventions. Authenticated TLS device configuration template. | Device authentication and ingestion (Phases 2–3) |
| Wearable device (ESP32) | [`wearable/`](wearable/) | Not started | Simulator (Phase 2); firmware (Phase 3) |

## Quick start (macOS)

See the [installation and run guide](documentation/user-guide/installation-guide.md) for prerequisites and troubleshooting.

```bash
scripts/verify_environment.sh              # read-only check of required tools
scripts/install_dependencies.sh            # .venv, Composer and npm packages, Flutter packages, .env files
scripts/download_ptbxl.sh --background     # PTB-XL 1.0.3 metadata + 100 Hz records (resumable)
scripts/start_all.sh                       # start every service in the background
scripts/status.sh                          # check services and backend health
scripts/run_tests.sh                       # run all automated checks
scripts/stop_all.sh                        # stop every service
```

| Service | Local address |
|---|---|
| Backend API health | <http://127.0.0.1:5001/api/v1/health> |
| Cardio Track dashboard | <http://127.0.0.1:8000> |
| Heart Guard (Flutter Web) | <http://localhost:3000> |
| MQTT broker | `mqtt://127.0.0.1:1883` (loopback only) |

Every service binds to `127.0.0.1` and is not reachable from the local network. The same actions are available as VS Code tasks (*Tasks: Run Task*).

## Verified results (Phase 1)

The final `scripts/run_tests.sh` run on 18 December 2026 passed **11 of 11** checks:

| Check | Result |
|---|---|
| Ruff lint | Passed |
| Ruff format check | Passed |
| pytest with branch coverage (backend, PTB-XL acquisition, MQTT) | 57 passed, 0 skipped; 62% coverage |
| Laravel Pint style check | Passed |
| PHPUnit (`php artisan test`) | 5 tests passed: 4 feature tests plus the Laravel scaffold example test |
| flutter analyze | No issues |
| flutter test | 15 passed |
| Live probe: backend health | Passed (`healthy`) |
| Live probe: Cardio Track page | Passed |
| Live probe: Heart Guard web assets | Passed |
| Live probe: MQTT publish-subscribe | Passed (10 of 10 QoS 1 messages, in order) |

The raw output is in [`documentation/evidence/phase1/`](documentation/evidence/phase1/).

These are software tests. **No machine-learning experiments have been run yet, and no model results are reported.**

## Repository layout

```text
backend/            Flask REST API (app factory, config, routes, services, schemas)
ml_engine/          Dataset acquisition (data/); preprocessing, features, models,
                    explainability and evaluation packages for Phase 2+
cardio-track/       Laravel clinician dashboard (Blade, Tailwind CSS, Chart.js)
heart_guard/        Flutter patient application (iOS and web)
wearable/           ESP32 firmware and wearable simulator (planned)
infrastructure/     Mosquitto configuration; database notes
datasets/           raw/ and processed/ data (git-ignored); metadata/ provenance records
results/            metrics/, figures/, experiments/ (populated only by real runs)
tests/              pytest suites for backend, ml_engine and infrastructure
scripts/            set-up, dataset, service and test automation (safe to rerun)
documentation/      architecture, requirements, testing, evidence, user guide
```

## Dataset

The primary dataset is **PTB-XL 1.0.3**, retrieved from PhysioNet (<https://physionet.org/content/ptb-xl/1.0.3/>) under the Creative Commons Attribution 4.0 International licence. The download covers the metadata and the 100 Hz records only. Raw data is **not** committed. Download it with `scripts/download_ptbxl.sh`, which writes provenance records to [`datasets/metadata/`](datasets/metadata/).

The local copy was verified against the official checksums. All 43,605 files matched. It contains 21,799 records from 18,869 patients, and no patient spans more than one of the recommended stratified folds.

Please cite:

- Wagner, P., Strodthoff, N., Bousseljot, R., Samek, W., & Schaeffter, T. (2022). PTB-XL, a large publicly available electrocardiography dataset (version 1.0.3). *PhysioNet*. RRID:SCR_007345. <https://doi.org/10.13026/kfzx-aw45>
- Wagner, P., Strodthoff, N., Bousseljot, R.-D., Kreiseler, D., Lunze, F.I., Samek, W., Schaeffter, T. (2020). PTB-XL: A Large Publicly Available ECG Dataset. *Scientific Data*. <https://doi.org/10.1038/s41597-020-0495-6>
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. *Nature Health*. <https://doi.org/10.1038/s44360-026-00096-z>

Local clinical data from National Hospital Kandy is **pending approval**. None is used or stored.

## Documentation

Start at the [documentation index](documentation/README.md). Key documents:

- [System architecture](documentation/architecture/system-architecture.md)
- [Requirements traceability matrix](documentation/requirements/requirements-traceability-matrix.md)
- [API and data contracts](documentation/architecture/api-data-contracts.md)
- [Research limitations](documentation/requirements/research-limitations.md)
- [Development log](documentation/evidence/development-log.md)
- [Changelog](CHANGELOG.md)

## Security and privacy

- Secrets live only in `.env` files, which are git-ignored and created with mode 0600 and random values. Templates are in `.env.example`.
- The development MQTT broker allows anonymous clients **only on the loopback interface**. An authenticated, TLS-encrypted device configuration is documented for Phase 3.
- Datasets, local databases, logs, model files and build output are excluded from version control.

See [security, privacy and research ethics](documentation/architecture/security-privacy-ethics.md).

## Licence

No software licence has been chosen for this repository yet. PTB-XL remains under CC BY 4.0 and is not redistributed here.
