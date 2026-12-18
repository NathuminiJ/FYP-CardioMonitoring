# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0.0, minor versions mark completed project phases.

## [Unreleased]

No changes yet. Next is Phase 2 (data and models), as planned in [system-architecture.md §9](documentation/architecture/system-architecture.md#9-phase-roadmap):

- PTB-XL preprocessing and features, and the single-lead pathway
- Logistic Regression, Random Forest, XGBoost and MLP models with patient-level evaluation
- Backend authentication, RBAC, patients and devices
- The wearable simulator and telemetry ingestion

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
[0.1.0]: #010---2026-12-18
