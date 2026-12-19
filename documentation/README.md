# Documentation Index

Project documentation for *Explainable AI-Based Remote Cardiovascular Risk Monitoring and Early Warning Framework for Post-Discharge Acute Coronary Syndrome (ACS) Patients Using Wearable Multi-Modal Physiological Data*. Author: W.M. Nathumini Pramuditha Jayathilake (CB012526), BSc (Hons) Computer Science, University of Staffordshire / APIIT Sri Lanka.

All documents distinguish what is **implemented and verified** in each phase from what is **planned** for later phases. Results quoted in them come from commands that were actually executed. Raw evidence is in [`evidence/phase1/`](evidence/phase1/), [`evidence/phase2-phase3/`](evidence/phase2-phase3/), [`evidence/phase6/`](evidence/phase6/) and [`evidence/phase7_phase8/`](evidence/phase7_phase8/), and Phase 1 steps are listed in [Appendix A of the development log](evidence/development-log.md#appendix-a-command-and-outcome-log).

## Phase 1 required documents

| Document | Contents |
|---|---|
| [System architecture](architecture/system-architecture.md) | Components, deployment view, mapping to the five research objectives, implemented vs planned |
| [Requirements traceability matrix](requirements/requirements-traceability-matrix.md) | Requirements traced to objectives, design, implementation, tests and evidence |
| [Technical decision records](architecture/technical-decision-records.md) | TDR-001 to TDR-050: the context, decision and consequences of each significant choice, with alternatives where relevant |
| [Data flow](architecture/data-flow.md) | Operational flows F0–F6 (health check implemented; telemetry, inference, alerting, connectivity and patient reports planned) and research flows R1–R3 (PTB-XL acquisition implemented; modelling planned), with Mermaid diagrams |
| [API and data contracts](architecture/api-data-contracts.md) | REST envelope, identifiers, units, timestamps, validation, missing data, provenance; ECG waveform kept separate from vital signs |
| [Research limitations](requirements/research-limitations.md) | Scientific, clinical, data, hardware and engineering limitations, with mitigations |
| [Development log](evidence/development-log.md) | Dated narrative, blockers and the complete command and outcome log |
| [Phase 1 testing report](testing/phase1-testing-report.md) | Test strategy, actual results, coverage, defects found and fixed, acceptance criteria |
| [Installation and run guide](user-guide/installation-guide.md) | Set-up, configuration, dataset download, services, verification, troubleshooting |
| [Project status report](../PROJECT_STATUS.md) | Current status per component, blockers and required user actions |

## Phase 2–3 recovery documents

| Document | Contents |
|---|---|
| [Dataset selection and justification](requirements/dataset-selection-and-justification.md) | PTB-XL cohort definitions, label rules, patient-level folds and exclusion counts |
| [ECG preprocessing pipeline](architecture/ecg-preprocessing-pipeline.md) | Filtering, signal quality, R-peak/delineation validation and device-pathway limits |
| [Feature engineering](architecture/feature-engineering.md) | Pathway A/B schemas, feature dictionary, QA results and limitations |
| [Phase 2–3 testing report](testing/phase2-phase3-testing-report.md) | Actual test/coverage results, artifact verification, acceptance gate and Phase 4 readiness check |
| [OpenCode handover audit](evidence/opencode-handover-audit.md) | Recovery audit, verified dataset facts and remaining gaps |

## Phase 4 documents

| Document | Contents |
|---|---|
| [Machine-learning pipeline](architecture/machine-learning-pipeline.md) | Leakage controls, frozen protocol, reproducible commands, artifact and inference contracts |
| [Phase 4 research results](../documentation/evidence/phase4-research-results.md) | Generated report from the verified experiment manifest and held-out metrics |
| [Phase 4 testing report](testing/phase4-testing-report.md) | Actual test, coverage, figure and artifact verification results |
| [Phase 4 development log](evidence/phase4-development-log.md) | Authorisation, implementation, defects found and fixed, and executed commands |

## Phase 5 documents

| Document | Contents |
|---|---|
| [Phase 5 testing report](testing/phase5-testing-report.md) | Actual SHAP/LIME test results and coverage status |
| [Phase 5 research results](evidence/phase5-research-results.md) | Genuine SHAP/LIME outputs, additivity/fidelity and latency for the frozen models |

## Phase 6 documents

| Document | Contents |
|---|---|
| [Phase 6 backend integration architecture](architecture/phase6-backend-integration.md) | Flask/SQLite API, pinned model contract, raw/precomputed inference, C4 telemetry, MQTT subscriber, explanations, health and research limits |
| [Phase 6 testing report](testing/phase6-testing-report.md) | 14 focused tests, full-suite results (280 passed, 58%), demo and health evidence, defects fixed |
| [Phase 6 development log](evidence/phase6-development-log.md) | Approach, executed commands, defects and preservation of Phase 1–5 artefacts |
| [Phase 6 research results](evidence/phase6-research-results.md) | Real PTB-XL replay score, SHAP output, telemetry dedupe and interpretation limits |
| [`evidence/phase6/`](evidence/phase6/) | Raw committed evidence: `phase6_demo.txt`, `run_tests_summary.txt`, `health_check.json` |

## Supporting documents

| Document | Contents |
|---|---|
| [MQTT topic conventions](architecture/mqtt-topic-conventions.md) | Namespace, device and system topics, QoS and retained-message rules, client identifiers, payload rules, security model |
| [Security, privacy and research ethics](architecture/security-privacy-ethics.md) | Regulatory position, trust boundaries, security controls, privacy by design, STRIDE threat model, electrical safety for bench testing, research ethics |
| [Reproducibility plan and controls](architecture/reproducibility.md) | What is controlled (dependency pinning, seeds, dataset version and folds), rebuilding from a clean checkout, non-determinism, the planned experiment manifest |
| [MQTT infrastructure](../infrastructure/mqtt/README.md) | Broker configuration and the planned authenticated ESP32 set-up |
| [Development environment report](evidence/phase1/environment_report.md) | Tool versions captured by `scripts/verify_environment.sh` |
| [Phase 4 readiness config](../config/phase4_readiness.json) | Frozen modelling protocol, recorded training authorisation and sealed-fold rules |
| [Phase 4 readiness checker](../scripts/check_phase4_readiness.py) | Read-only acceptance check; never trains a model |
| [Changelog](../CHANGELOG.md) | Changes per release (0.1.0 = Phase 1; 0.2.0 = verified Phase 2–3) |

## Component READMEs

| README | Covers |
|---|---|
| [Cardio Track](../cardio-track/README.md) | Laravel dashboard: status, request flow, configuration, run and test |
| [Heart Guard](../heart_guard/README.md) | Flutter app: status, structure, web and iOS builds, tests |
| [Wearable](../wearable/README.md) | Planned firmware and simulator, available hardware, provenance, bench-testing safety rules |
| [Datasets](../datasets/README.md) | Directory layout, PTB-XL acquisition and verification, rules against data leakage, NHK data status |
| [Results](../results/README.md) | Planned layout of metrics, figures and experiments, and traceability rules |
| [Database notes](../infrastructure/database/README.md) | Development databases, planned migrations, storage rules |

## Phase 1 evidence files ([`evidence/phase1/`](evidence/phase1/))

| File | What it shows |
|---|---|
| `run_tests_output.txt` | Final `scripts/run_tests.sh` run: 11/11 checks passed |
| `pytest_results.txt` | pytest run with per-file coverage |
| `python_env_verification.json` | Imports, `pip check` and smoke checks on synthetic data |
| `mqtt_pubsub_result.json` | 20-message QoS 1 publish-subscribe round trip |
| `pip_audit.txt` | Python dependency vulnerability audit: 165 pinned packages, 0 known vulnerabilities |
| `ptbxl_verify_records100.txt` | Full SHA-256 verification of the PTB-XL metadata and 100 Hz records |
| `network_exposure.txt` | Listening sockets: every service bound to loopback |
| `ui_network_check.txt` | Chrome network log of both user interfaces: no third-party requests |
| `git_ignore_check.txt` | `git check-ignore` results for 26 sensitive or generated paths (26/26 ignored) |
| `flutter_doctor.txt`, `flutter_devices.txt` | Flutter toolchain and devices |
| `heart_guard_ios_build_blocker.txt` | The native iOS build failure and its cause |
| `cardio_track_system_status.png`, `cardio_track_system_status_narrow_500px.png` | Cardio Track system-status page (desktop and narrow layouts) |
| `heart_guard_web_system_status.png` | Heart Guard web system-status screen |
| `environment_report.md` | Tool-version report |

Dataset provenance and verification records are in [`../datasets/metadata/`](../datasets/metadata/).
