# Technical Decision Records (TDRs)

| Item | Value |
|---|---|
| Document status | v1.0, end of Phase 1 (18 December 2026) |
| Format | Lightweight architecture decision records: context, decision, alternatives, consequences, evidence |
| Status values | **Accepted**: in force and implemented where applicable. **Proposed**: the intended direction, to be confirmed with evidence in a later phase. **Superseded**: replaced by a later TDR, which is linked. |
| Change control | A decision is never edited silently. A changed decision gets a new TDR that supersedes the old one, and a `CHANGELOG.md` entry. |

| TDR | Title | Status |
|---|---|---|
| [001](#tdr-001-single-repository-with-component-directories) | Single repository with component directories | Accepted |
| [002](#tdr-002-python-311-virtual-environment-with-a-pinned-lock-file) | Python 3.11 virtual environment with a pinned lock file | Accepted |
| [003](#tdr-003-flask-backend-is-the-single-system-of-record) | Flask backend is the single system of record | Accepted |
| [004](#tdr-004-mqtt-with-eclipse-mosquitto-for-device-telemetry) | MQTT with Eclipse Mosquitto for device telemetry | Accepted |
| [005](#tdr-005-versioned-rest-api-with-a-uniform-response-envelope) | Versioned REST API with a uniform response envelope | Accepted |
| [006](#tdr-006-sqlite-for-development-behind-sqlalchemy) | SQLite for development behind SQLAlchemy | Accepted |
| [007](#tdr-007-separate-ecg-waveform-and-physiological-telemetry-streams) | Separate ECG waveform and physiological telemetry streams | Accepted |
| [008](#tdr-008-backend-port-5001) | Backend port 5001 | Accepted |
| [009](#tdr-009-development-servers-without-reverse-dns-lookup) | Development servers without reverse-DNS lookup | Accepted |
| [010](#tdr-010-cors-with-an-explicit-origin-allow-list) | CORS with an explicit origin allow-list | Accepted |
| [011](#tdr-011-ptb-xl-103-at-100-hz-with-the-recommended-folds) | PTB-XL 1.0.3 at 100 Hz with the recommended folds | Accepted |
| [012](#tdr-012-single-lead-model-pathway) | Single-lead model pathway | Proposed |
| [013](#tdr-013-experimental-score-terminology) | "Experimental score" terminology | Accepted |
| [014](#tdr-014-two-dimensional-provenance-model) | Two-dimensional provenance model | Accepted |
| [015](#tdr-015-pseudonymous-identifiers-and-device-id-format) | Pseudonymous identifiers and device ID format | Accepted |
| [016](#tdr-016-self-contained-flutter-web-build-and-development-only-ios-transport-exception) | Self-contained Flutter Web build and development-only iOS transport exception | Accepted |
| [017](#tdr-017-never-present-stale-or-missing-data-as-current) | Never present stale or missing data as current | Accepted |
| [018](#tdr-018-wfdb-63-read_record-api) | wfdb 6.3 `read_record` API | Accepted |
| [019](#tdr-019-minimal-third-party-runtime-dependencies-in-the-user-interfaces) | Minimal third-party runtime dependencies in the user interfaces | Accepted |
| [020](#tdr-020-portable-idempotent-automation-scripts) | Portable, idempotent automation scripts | Accepted |
| [021](#tdr-021-secrets-management) | Secrets management | Accepted |
| [022](#tdr-022-test-isolation-strategy) | Test isolation strategy | Accepted |
| [023](#tdr-023-no-ai-assistant-tooling-in-the-application-dependencies) | No AI-assistant tooling in the application dependencies | Accepted |

---

## TDR-001: Single repository with component directories

* **Context.** The project has five deliverables in four languages (Python, PHP, Dart, C++ firmware) that share data contracts and must be assessed as one integrated system.
* **Decision.** One Git repository with top-level component directories (`backend/`, `ml_engine/`, `cardio-track/`, `heart_guard/`, `wearable/`, `infrastructure/`, `datasets/`, `results/`, `documentation/`, `scripts/`, `tests/`). Each sub-project keeps its own native tooling: `composer`/`npm` in `cardio-track/` and `pub` in `heart_guard/`.
* **Alternatives.** Multiple repositories (harder to version contracts together and to assess). A polyglot build tool such as Bazel or Nx (unnecessary complexity for one developer).
* **Consequences.** (+) One commit can change a contract and every consumer together, and the examiner sees one history. (−) The root `.gitignore` must cover every ecosystem. It does, and this was checked before the initial commit.

## TDR-002: Python 3.11 virtual environment with a pinned lock file

* **Context.** macOS ships Python 3.9.6, which is too old for parts of the ML stack. The brief asks for Python 3.11 where compatible and for reproducible research.
* **Decision.** Homebrew `python@3.11` (3.11.18) with a project-local `.venv`:
  * `requirements.txt` holds the direct dependencies with compatible-release ranges.
  * `requirements-lock.txt` holds `pip freeze` of the verified environment (165 packages), and installations use it.
  * XGBoost's OpenMP runtime comes from Homebrew `libomp` (no sudo).
  * The dataset tooling (`ml_engine/data/*.py`, `scripts/serve_static.py`) stays standard-library-only and Python 3.9-compatible, so it runs before the virtual environment exists.
* **Alternatives.** Conda (heavier, and mixes package ecosystems). Poetry or uv (extra tooling the brief does not require). The system Python (too old).
* **Consequences.** (+) The environment can be recreated exactly with `scripts/install_dependencies.sh`. (−) The lock file is macOS arm64-specific in practice, because some wheels are platform-specific. This is documented in [reproducibility.md](reproducibility.md).
* **Evidence.** All 27 required modules import and `pip check` is clean ([python_env_verification.json](../evidence/phase1/python_env_verification.json)). The XGBoost import failed until `libomp` was installed ([development log](../evidence/development-log.md)).

## TDR-003: Flask backend is the single system of record

* **Context.** Two user interfaces (Laravel and Flutter) and the device pipeline all need the same patient, device, telemetry, prediction and alert data. Duplicated business logic or databases would diverge and weaken the audit trail.
* **Decision.**
  * The Flask backend owns all domain data, validation, ML inference, XAI, alert logic and auditing.
  * Cardio Track is a **server-rendered client** of the backend REST API (`BackendApiClient`). Its own SQLite database holds only Laravel framework tables (sessions, cache, jobs, and the skeleton `users` table, which holds no domain data).
  * Heart Guard calls the REST API directly.
  * Neither UI subscribes to MQTT.
* **Alternatives.** Laravel as the main backend, with Python only for ML (splits the domain logic across two languages). Shared database access from both Laravel and Flask (no single place for validation and audit).
* **Consequences.** (+) One audit trail, one validation layer, one place for role-based access control. (+) The clinician's browser never holds backend tokens. (−) Cardio Track depends on the backend being available. It shows an explicit "unreachable" state (TDR-017).
* **Evidence.** `cardio-track/config/cardiomon.php`, `app/Services/BackendApiClient.php`, 4 feature tests in `tests/Feature/SystemStatusTest.php`.

## TDR-004: MQTT with Eclipse Mosquitto for device telemetry

* **Context.** The ESP32 needs a lightweight, reconnect-tolerant protocol with delivery guarantees per message class, retained device status and Last Will notification.
* **Decision.**
  * MQTT 3.1.1/5 through Eclipse Mosquitto 2.1.4.
  * Development: a loopback-only listener (`127.0.0.1:1883`) with anonymous access, which is never reachable from the network.
  * Devices (Phase 3): a TLS listener on 8883 with per-device credentials and topic ACLs. The validated template is `infrastructure/mqtt/mosquitto.device.conf.example`.
  * Topic namespace `cardiomon/v1/...` ([mqtt-topic-conventions.md](mqtt-topic-conventions.md)).
* **Alternatives.** HTTP POST from the device (no persistent session, LWT or QoS, and higher overhead per sample). WebSockets (no broker semantics). Cloud IoT hubs (a privacy and cost risk for a student project).
* **Consequences.** (+) Standard, inspectable, well supported on the ESP32 (PubSubClient or esp-mqtt). (−) An extra service to run and secure. Anonymous access must never leave loopback, and this was checked: `nc -z <LAN IP> 1883` failed.
* **Evidence.** CLI and Python publish/subscribe tests (20/20 QoS 1 messages in order). `mosquitto --test-config` passes for the development config and for the rendered device template.

## TDR-005: Versioned REST API with a uniform response envelope

* **Context.** Three clients written in different languages need predictable success and error handling and traceable requests.
* **Decision.**
  * All endpoints live under `/api/v1`.
  * Every response is `{success, data, error, meta:{request_id, timestamp, api_version}}`.
  * Errors carry stable `UPPER_SNAKE_CASE` codes and never expose internal messages.
  * Each request gets an `X-Request-ID`, either validated from the client or generated.
  * Request bodies will be validated by Pydantic models with `extra = "forbid"`.
* **Alternatives.** Bare JSON with HTTP status only (inconsistent error handling across clients). GraphQL (unnecessary for this domain).
* **Consequences.** (+) Clients share a single parsing path, and errors are testable and documented. (−) A slightly larger payload.
* **Evidence.** `backend/responses.py`, `backend/errors.py`, 9 error tests and 11 health tests.

## TDR-006: SQLite for development behind SQLAlchemy

* **Context.** Development and the demonstration run on one laptop. The brief specifies SQLite initially.
* **Decision.** SQLite (`backend/instance/cardiomonitoring_dev.db`, git-ignored) through Flask-SQLAlchemy 3.1 / SQLAlchemy 2.1, with Flask-Migrate (Alembic) for schema migrations from Phase 2. Code uses only portable SQLAlchemy constructs, so the URL can point to PostgreSQL later without code changes.
* **Alternatives.** PostgreSQL from day one (an extra service, unnecessary at prototype scale). Raw SQL (no migrations or portability).
* **Consequences.** (+) Zero setup and easy to reset. (−) SQLite allows one writer at a time. High-rate ECG ingestion will be batched and load-tested in Phase 3. If SQLite proves insufficient, PostgreSQL will be adopted through a new TDR.

## TDR-007: Separate ECG waveform and physiological telemetry streams

* **Context.** ECG is a high-rate waveform (250 samples/s). Heart rate, SpO₂, temperature and activity are low-rate derived measurements. The two have different loss tolerance, storage volume and analysis needs.
* **Decision.** Separate MQTT topics, payload schemas, QoS and storage:
  * `.../ecg`: QoS 0, 1 s packets. A lost live packet is detected as a gap rather than retransmitted late.
  * `.../vitals`: QoS 1, every 5 s.
  * `.../backfill/*`: QoS 1.
  * `.../heartbeat`: QoS 1.
  * `.../status`: retained, with a Last Will.
* **Alternatives.** One combined stream (forces waveform rate or QoS onto vitals and mixes retention policies). QoS 1 for live ECG (retransmission storms on weak Wi-Fi delay newer data).
* **Consequences.** (+) Each stream can be tuned and validated independently, and the ML pipeline consumes only ECG windows. (−) The backend must align streams by timestamp to build context, specified in contracts C3, C4 and C7.

## TDR-008: Backend port 5001

* **Context.** On macOS 12 and later, port 5000 is used by the AirPlay Receiver (ControlCenter). Phase 1 confirmed this with `lsof`.
* **Decision.** The backend listens on `127.0.0.1:5001`, configurable through `BACKEND_PORT`.
* **Consequences.** (+) No conflict with system services, and users do not need to disable AirPlay. (−) Differs from the Flask default, so it is documented everywhere.

## TDR-009: Development servers without reverse-DNS lookup

* **Context.** The backend restarted reliably the first time but stalled for about 35 s on the next start. Diagnosis showed that `socket.getfqdn("127.0.0.1")` took 35.006 s on this Mac. It is called by `http.server.HTTPServer.server_bind()` after binding but before listening, so health probes timed out.
* **Decision.** `backend/devserver.py` provides `LocalDevServer`, a Werkzeug `ThreadedWSGIServer` whose `server_bind()` skips the reverse-DNS lookup. `python -m backend` uses it unless `FLASK_DEBUG` is set. `scripts/serve_static.py` (the Heart Guard web server) applies the same fix. Readiness waits in `scripts/lib/common.sh` use wall-clock deadlines.
* **Alternatives.** Editing `/etc/hosts` (a system-wide change that needs sudo). Gunicorn (not needed for development, and production serving is out of scope for Phase 1).
* **Consequences.** (+) Start-up takes about 1 s instead of up to 35 s. (−) Debug mode with the auto-reloader (`FLASK_DEBUG=1`) still uses the standard server and can stall. This is a documented limitation, and the VS Code debugger configuration does not use the reloader.
* **Evidence.** `tests/backend/test_devserver.py` fails without the fix and passes with it.

## TDR-010: CORS with an explicit origin allow-list

* **Context.** Heart Guard Web (`:3000`) calls the backend from a browser. Wildcard CORS would let any website read API responses through a user's browser.
* **Decision.** Origins come from `CORS_ALLOWED_ORIGINS` (loopback ports 8000 and 3000 in development). Wildcards are rejected with a `ConfigurationError`. `always_send=False` means requests without an `Origin` header receive no CORS headers.
* **Consequences.** (+) Least privilege and no misleading headers. (−) Each new client origin must be configured explicitly.
* **Evidence.** `test_health_cors_allows_only_configured_origins` and `test_health_sends_no_cors_headers_without_origin`. The second fails without `always_send=False`.

## TDR-011: PTB-XL 1.0.3 at 100 Hz with the recommended folds

* **Context.** RO2 needs a large, public, well-documented ECG dataset with reliable labels and a patient-level split that prevents leakage.
* **Decision.**
  * Use PTB-XL 1.0.3 (21,799 records, 18,869 patients, CC BY 4.0, DOI 10.13026/kfzx-aw45).
  * Download the metadata and `records100` only. The 500 Hz data is not needed because the wearable pathway resamples to 100 Hz. It would also add an estimated 2.6 GB: five times the 100 Hz signal data, which took 126.5 min to download on this connection.
  * Use the authors' `strat_fold`: folds 1–8 train, 9 validation, 10 test.
  * Acquisition uses a standard-library downloader with resumable Range requests, retries, SHA-256 verification against the published `SHA256SUMS.txt`, and an append-only provenance log.
  * Other datasets (MIT-BIH, Cleveland) are used only in separate, justified experiments and are never merged with PTB-XL into synthetic patients.
* **Alternatives.** Kaggle re-uploads (unclear provenance). `wfdb.dl_database` (no checksum verification or provenance log). Random splits (patient leakage).
* **Consequences.** (+) Verifiable integrity: 43,605 files and 0 checksum mismatches. 0 patients span folds. (−) 100 Hz limits fine morphology analysis. This is acceptable for the interval and morphology features planned.
* **Evidence.** [ptbxl_verify_records100.txt](../evidence/phase1/ptbxl_verify_records100.txt), `datasets/metadata/ptbxl_verification_report.json`, `datasets/metadata/ptbxl_provenance.json`, 23 tests in `tests/ml_engine/test_ptbxl_acquisition.py`.

## TDR-012: Single-lead model pathway

* **Status.** Proposed. It will be confirmed with validation-fold evidence in Phase 2.
* **Context.** PTB-XL is clinical 12-lead ECG. The wearable (AD8232) records a single lead with uncalibrated gain and more motion noise. A 12-lead model cannot be applied to the wearable signal.
* **Decision (proposed).**
  * Train the deployable models on **one PTB-XL lead** that approximates the wearable electrode configuration (candidates: lead I and lead II), with the choice justified on fold 9.
  * Report a 12-lead reference model to quantify the performance cost.
  * Use amplitude-normalised and interval-based features, so the uncalibrated wearable gain does not matter.
  * Apply identical preprocessing code to dataset and device signals.
  * Wearable inference is presented as a feasibility demonstration, not as validated performance.
* **Consequences.** (+) A defensible, transparent bridge between the dataset and the device. (−) A lower ceiling on performance, and domain shift remains. Both are acknowledged in [research-limitations.md](../requirements/research-limitations.md).

## TDR-013: "Experimental score" terminology

* **Context.** The models classify ECG patterns in retrospective data. Calling their output "risk" or a "probability of deterioration" would overstate what was validated and could mislead clinicians or patients.
* **Decision.**
  * The model output field is `experimental_score` with a `decision_threshold` and a `predicted_label` such as `abnormal_pattern_suspected`.
  * Every prediction carries a disclaimer.
  * The UIs label it "experimental classification score — research prototype, not for clinical use".
  * The words "risk probability" are never used for this output.
* **Consequences.** (+) Scientific honesty, and the wording matches what the evaluation supports. (−) Less immediately intuitive wording. Narratives (C8/C9) explain it in plain language.

## TDR-014: Two-dimensional provenance model

* **Context.** The brief requires distinguishing real, recorded, simulated and physical-sensor data, including late (buffered) data.
* **Decision.** Two orthogonal fields on every measurement, prediction and explanation:
  * `data_origin` ∈ {`physical_sensor`, `public_dataset`, `simulated`, `manual_entry`, `test_fixture`};
  * `delivery_mode` ∈ {`live`, `backfill`, `replay`}.

  `source_ref` is required for dataset and simulated data. UIs badge anything that is not `physical_sensor` + `live`.
* **Alternatives.** A single `source` enumeration (cannot express "physical sensor data delivered late", nor "dataset record replayed").
* **Consequences.** (+) The evaluation chapter can report results per provenance class, and demonstrations cannot pass simulated data off as live. (−) Two fields to validate everywhere, enforced by Pydantic models in Phase 2.

## TDR-015: Pseudonymous identifiers and device ID format

* **Context.** Health data must be separable from identity, and MQTT topics are visible to any subscriber with broker access.
* **Decision.**
  * `patient_id` is a random UUID v4. Direct identifiers exist only in the `patients` table and never appear in MQTT payloads, topics, logs, ML datasets or audit details.
  * Device IDs match `^cm-(esp32|sim)-[0-9a-f]{6}$`. The prefix distinguishes physical from simulated devices, and the suffix comes from the ESP32 eFuse MAC. The format is topic-safe.
  * Data is attributed to patients through time-bounded device assignments.
* **Consequences.** (+) A compromised broker or log file reveals no identities. Simulated devices are recognisable from the ID alone. (−) The backend must resolve the device-to-patient mapping per timestamp.

## TDR-016: Self-contained Flutter Web build and development-only iOS transport exception

* **Context.** By default, Flutter Web downloads CanvasKit from Google's CDN (`www.gstatic.com`) and fonts from Google Fonts (`fonts.gstatic.com`). That leaks usage to a third party and breaks offline demonstrations. On iOS, App Transport Security blocks plain-HTTP calls to the local backend.
* **Decision.**
  * Build web with `flutter build web --release --no-web-resources-cdn`. CanvasKit and the Roboto font are then bundled and served locally by `scripts/serve_static.py`, with correct MIME types and security headers.
  * In `ios/Runner/Info.plist`, `NSAllowsLocalNetworking` is enabled for development only, with a comment. Production builds must use HTTPS.
* **Consequences.**
  * (+) Works offline: rendering was identical with external DNS blocked (step 64).
  * (+) A Chrome network log shows that all 13 requests made by the current screen go to `localhost:3000` or the backend on `127.0.0.1:5001`; there are no third-party requests (step 106, [`ui_network_check.txt`](../evidence/phase1/ui_network_check.txt)).
  * (−) The build output is larger.
  * (−) Only Roboto is bundled. Text needing glyphs outside Roboto, such as emoji or non-Latin scripts, would make the engine download fallback fonts from Google Fonts. The engine still contains that default URL. Later screens must avoid such glyphs or host the fallback fonts locally (engine `fontFallbackBaseUrl` setting).
  * (−) The iOS setting must be revisited before any non-local deployment.

## TDR-017: Never present stale or missing data as current

* **Context.** In a monitoring system, showing an old reading as current is a safety hazard, and so is replacing a missing value with zero or interpolation.
* **Decision.**
  * When a refresh fails, the UIs clear the previous status and show an explicit unreachable or unhealthy state with the time of the attempt.
  * Missing measurements are `null` with a `missing_reason` and are drawn as gaps.
  * The backend never imputes values for storage or display.
* **Evidence (Phase 1).**
  * Cardio Track `test_status_page_reports_unreachable_backend_without_failing`.
  * Heart Guard `backend_health_controller_test.dart`. It fails if the clearing line is removed.
  * Health status mapping tests (`degraded` and `unhealthy`).

## TDR-018: wfdb 6.3 `read_record` API

* **Context.** In wfdb 6.3.0, the long-standing `rdrecord`/`rdsamp` functions are deprecated in favour of `wfdb.read_record(path, layout="uniform")`. That call returns a record whose `.signals.values` is `(samples × leads)` in mV, with metadata such as `.metadata.fs`.
* **Decision.** All new code uses `read_record`. The deprecated functions are not used, which avoids future breakage and warnings in experiment logs.
* **Evidence.** Verified on PTB-XL record `records100/00000/00001_lr`, with `DeprecationWarning` treated as an error: wfdb 6.3.0 returned shape (1000, 12), float64, fs = 100, with no warning.

## TDR-019: Minimal third-party runtime dependencies in the user interfaces

* **Context.** Every runtime dependency or remote asset is a privacy, availability and supply-chain risk, and clinical dashboards should not contact third parties.
* **Decision.**
  * Cardio Track uses the system font stack (the skeleton's remote font CDN was removed) and bundles Chart.js 4.6.3 through Vite, with no script CDNs. `npm audit --omit=dev` found 0 vulnerabilities.
  * Laravel Boost (an AI-agent development aid) was not installed.
  * Heart Guard adds only the four packages the brief requires (`http`, `provider`, `fl_chart`, `intl`) to the Flutter SDK packages.
* **Consequences.** (+) The dashboard makes no external requests: the only URL in the built assets is a licence comment. (−) Less visual polish from web fonts, which is acceptable.

## TDR-020: Portable, idempotent automation scripts

* **Context.** macOS ships `/bin/bash` 3.2 (no associative arrays, different `set -u` semantics) and has no `timeout` command. Scripts must be safe to rerun and must not need sudo.
* **Decision.**
  * All scripts in `scripts/` are bash 3.2-compatible and share `scripts/lib/common.sh`.
  * They are idempotent: they skip work that is already done and keep existing secrets.
  * They never call `sudo`. Privileged steps are printed for the user to run.
  * They track background services through PID files in `.run/`, stop processes only by recorded PID, and exit non-zero with a `[FAIL]` message on error.
* **Evidence.** Reruns of `install_dependencies.sh`, `download_ptbxl.sh --scope metadata` and `start_all.sh`/`stop_all.sh` completed without changes or errors (testing report).

## TDR-021: Secrets management

* **Decision.**
  * `.env` files are never committed. `.env.example` documents every variable without values that work as secrets.
  * `scripts/create_env.py` generates 64-character random `SECRET_KEY` and `JWT_SECRET_KEY` values (file mode 0600) and never overwrites existing secrets.
  * The Laravel `APP_KEY` comes from `php artisan key:generate`, and `cardio-track/.env` is set to mode 0600.
  * Production configuration refuses placeholder or short secrets.
  * MQTT password, ACL, certificate and key files (`infrastructure/mqtt/secrets/`, `certs/`, `acl.conf`, `*.pem`, `*.key`) and firmware `secrets.h` are git-ignored.
* **Evidence.** `tests/backend/test_config.py` (10 tests). The pre-commit check of staged files is recorded in the development log.

## TDR-022: Test isolation strategy

* **Decision.**
  * The backend `testing` profile ignores `.env` and uses fixed test secrets and an in-memory SQLite database (`sqlite:///:memory:`).
  * Laravel tests call `Http::preventStrayRequests()` (no real backend calls) and `withoutVite()`.
  * Flutter tests use `MockClient`.
  * MQTT tests are marked `integration` and **skip with a clear reason** when the local broker is not running. They never fake a pass.
  * Live end-to-end probes run separately (`scripts/run_tests.sh integration`).
* **Consequences.** (+) Unit tests are deterministic and offline. Integration evidence is gathered against real running services. (−) A run without the broker reports skips, which must be read as "not verified", not as passes.

## TDR-023: No AI-assistant tooling in the application dependencies

* **Context.** The Laravel installer generated `cardio-track/AGENTS.md` and an identical `cardio-track/CLAUDE.md`. They tell AI coding agents to install Laravel Boost (`composer require laravel/boost --dev`, then `php artisan boost:install`) before changing the application. If PHP is missing, they also suggest `curl | bash` installers.
* **Decision.** Laravel Boost is **not** installed. The generated files are kept unmodified as part of the scaffold, and this record documents why their bootstrap step was not followed.
* **Alternatives.** (1) Install Boost. This adds a development dependency and generated configuration that no system requirement needs, contrary to the brief's instruction to avoid unnecessary frameworks. (2) Delete or rewrite the files. That would alter scaffold output for no functional gain.
* **Consequences.** (+) The dependency set contains only what the system needs. (−) An AI assistant that reads `cardio-track/AGENTS.md` may suggest installing Boost again. Such suggestions should be declined unless this TDR is superseded. PHP 8.6.1 and Composer 2.11.4 are installed through Homebrew, so the files' prerequisite installers are never needed.
* **Evidence.** `cardio-track/composer.lock` contains no `laravel/boost` package.
