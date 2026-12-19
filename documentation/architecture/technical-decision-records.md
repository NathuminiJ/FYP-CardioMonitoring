# Technical Decision Records (TDRs)

| Item | Value |
|---|---|
| Document status | v1.1, end of Phases 2–3 (18 December 2026). v1.0 (end of Phase 1) held TDR-001 to TDR-023. |
| Format | Lightweight architecture decision records: context, decision, alternatives, consequences, evidence |
| Status values | **Accepted**: in force and implemented where applicable. **Proposed**: the intended direction, to be confirmed with evidence in a later phase. **Superseded**: replaced by a later TDR, which is linked. **Partly superseded**: some elements replaced by a later, linked TDR; the rest stays in force. **Provisional**: accepted for current work, to be revisited when a named dependency (for example, the confirmed electrode placement) is resolved. |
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
| [012](#tdr-012-single-lead-model-pathway) | Single-lead model pathway | Partly superseded by [024](#tdr-024-provisional-single-lead-ii-for-the-wearable-compatible-pathway) |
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
| [024](#tdr-024-provisional-single-lead-ii-for-the-wearable-compatible-pathway) | Provisional single lead II for the wearable-compatible pathway | Accepted (provisional) |
| [025](#tdr-025-ptb-xl-as-a-research-proxy-and-ptb-xl-as-a-reference-only) | PTB-XL as a research proxy and PTB-XL+ as a reference only | Accepted |
| [026](#tdr-026-official-stratified-folds-as-the-only-partition) | Official stratified folds as the only partition | Accepted |
| [027](#tdr-027-binary-mi-target-likelihood-threshold-and-two-cohorts) | Binary MI target, likelihood threshold and two cohorts | Accepted |
| [028](#tdr-028-exclusion-manifest-and-adult-population-eligibility) | Exclusion manifest and adult population eligibility | Accepted |
| [029](#tdr-029-zero-phase-butterworth-band-pass-filter-without-a-notch-filter) | Zero-phase Butterworth band-pass filter without a notch filter | Accepted |
| [030](#tdr-030-signal-quality-with-hard-failures-and-soft-flags) | Signal quality with hard failures and soft flags | Accepted |
| [031](#tdr-031-neurokit2-primary-and-pantompkins-secondary-r-peak-detectors) | NeuroKit2 primary and Pan–Tompkins secondary R-peak detectors | Accepted |
| [032](#tdr-032-dominant-deflection-polarity-for-r-peak-detection) | Dominant-deflection polarity for R-peak detection | Accepted |
| [033](#tdr-033-two-stage-cached-resumable-processing-with-bounded-parallelism) | Two-stage, cached, resumable processing with bounded parallelism | Accepted |
| [034](#tdr-034-versioned-parquet-and-csv-outputs-with-provenance-metadata) | Versioned Parquet and CSV outputs with provenance metadata | Accepted |
| [035](#tdr-035-separate-multi-lead-and-single-lead-schemas-with-column-roles) | Separate multi-lead and single-lead schemas with column roles | Accepted |
| [036](#tdr-036-median-beat-delineation-for-morphology-features) | Median-beat delineation for morphology features | Accepted |
| [037](#tdr-037-delineation-calibration-on-training-data-and-validation-against-ptb-xl-12sl) | Delineation calibration on training data and validation against PTB-XL+ 12SL | Accepted |
| [038](#tdr-038-qrs-plausibility-gate) | QRS plausibility gate | Accepted |
| [039](#tdr-039-measured-st-segment-effect-of-filtering-and-windowed-zero-phase-filtering-on-the-device) | Measured ST-segment effect of filtering and windowed zero-phase filtering on the device | Accepted |
| [040](#tdr-040-short-record-heart-rate-variability-features-with-caveats) | Short-record heart-rate variability features with caveats | Accepted |
| [041](#tdr-041-multimodal-interfaces-without-fabricated-pairing) | Multimodal interfaces without fabricated pairing | Accepted |
| [042](#tdr-042-feature-quality-assurance-on-training-data-only) | Feature quality assurance on training data only | Accepted |
| [043](#tdr-043-deterministic-accessible-research-figures) | Deterministic, accessible research figures | Accepted |
| [044](#tdr-044-demographic-cleaning-rules) | Demographic cleaning rules | Accepted |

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

* **Status.** Partly superseded by [TDR-024](#tdr-024-provisional-single-lead-ii-for-the-wearable-compatible-pathway) on 18 December 2026. Originally: Proposed, to be confirmed with validation-fold evidence in Phase 2.
* **Context.** PTB-XL is clinical 12-lead ECG. The wearable (AD8232) records a single lead with uncalibrated gain and more motion noise. A 12-lead model cannot be applied to the wearable signal.
* **Decision (proposed).**
  * Train the deployable models on **one PTB-XL lead** that approximates the wearable electrode configuration (candidates: lead I and lead II), with the choice justified on fold 9.
  * Report a 12-lead reference model to quantify the performance cost.
  * Use amplitude-normalised and interval-based features, so the uncalibrated wearable gain does not matter.
  * Apply identical preprocessing code to dataset and device signals.
  * Wearable inference is presented as a feasibility demonstration, not as validated performance.
* **Consequences.** (+) A defensible, transparent bridge between the dataset and the device. (−) A lower ceiling on performance, and domain shift remains. Both are acknowledged in [research-limitations.md](../requirements/research-limitations.md).
* **Update (Phases 2–3).** The original text above is kept unchanged.
  * **Implemented:** the single-lead pathway (Pathway B, 45 features), the 12-lead reference feature set (Pathway A, 397 features) and one preprocessing code path shared by both.
  * **Changed by TDR-024:** the lead (II) was chosen provisionally on prior grounds, not on fold-9 performance. Amplitude normalisation was **not** applied: features stay in calibrated mV because MI criteria are defined in mV. Before wearable inference, Phase 4 must bench-calibrate the AD8232 gain or use the 22 gain-insensitive features (L-41).
  * **Still open (Phase 4):** the 12-lead reference model, any fold-9 comparison of lead I and lead II, and the wearable feasibility demonstration.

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

---

## Phases 2–3 decisions (dataset, preprocessing and features)

Phase numbers follow the Phase 2–3 brief: Phases 2–3 are the dataset, preprocessing and feature work, and Phase 4 is comparative model training. The Phase 1 roadmap used different numbers (see [PROJECT_STATUS.md](../../PROJECT_STATUS.md)).

## TDR-024: Provisional single lead II for the wearable-compatible pathway

* **Status.** Accepted, **provisional**. It partly supersedes [TDR-012](#tdr-012-single-lead-model-pathway).
* **Context.** The AD8232 records one lead, and the garment electrode placement is not yet confirmed. Pathway B needs a single PTB-XL lead now, so that features exist before Phase 4. The Phase 1 contract example uses `approximate_lead: "lead_i_like"`, the lead measured by the default AD8232 RA/LA/RL placement.
* **Decision.**
  * Pathway B uses **lead II**, set by one configuration value (`FeatureConfig.single_lead = "II"`).
  * Lead II is the conventional rhythm-monitoring lead. It faces the inferior wall: 2,241 of the 4,132 primary MI records (54.2 %) carry a qualifying inferior statement, against 996 (24.1 %) involving the lateral wall that lead I faces.
  * Pathway B features are absolute calibrated mV values, not amplitude-normalised ones. MI criteria (ST deviation, Q waves) are defined in mV, and PTB-XL is calibrated.
  * Before wearable inference, Phase 4 must either bench-calibrate the AD8232 gain in mV or train an amplitude-invariant sub-schema of the 22 gain-insensitive features (L-41).
  * The device's `approximate_lead` must equal the Pathway B training lead.
* **Alternatives.** (1) Lead I: better quality in training (88.7 % "good" against 82.0 %) and the default AD8232 placement, but it misses inferior MI, the most frequent territory here. (2) Choosing the lead by fold-9 model performance now: impossible before Phase 4, and the lead must ultimately follow the hardware placement. (3) Amplitude normalisation, as TDR-012 proposed: it would discard the mV scale on which ST and Q-wave criteria depend.
* **Consequences.** (+) A transparent, single-value choice; switching leads takes one configuration change and an extraction re-run of about 5 minutes. (−) 45.8 % of MI records have no inferior statement, so a lead II model is expected to miss many anterior infarctions (L-38). The garment must place the positive electrode on the lower left torso to obtain a lead II-like signal.
* **Evidence.** [feature-engineering.md §9](feature-engineering.md#9-pathway-b-wearable-compatibility-and-domain-shift), `test_single_lead_schema_depends_only_on_the_configured_lead`.

## TDR-025: PTB-XL as a research proxy and PTB-XL+ as a reference only

* **Context.** National Hospital Kandy (NHK) data is pending. The project needs a public, labelled ECG dataset now, and an independent check of its own automatic delineation.
* **Decision.**
  * PTB-XL 1.0.3 is the **research proxy** for the ECG classification component. It is not a post-discharge ACS cohort, and no NHK record is fabricated or simulated.
  * PTB-XL+ 1.0.1 (DOI 10.13026/g6h6-7g88) supplies GE 12SL measurements that are used **only** as reference values to validate this project's delineation and R-peak detection. None of its measurements or labels is a model input.
  * Raw data stays under `datasets/raw/` and is never modified or committed.
* **Alternatives.** Using 12SL measurements as features: they come from 500 Hz recordings and a commercial algorithm the wearable cannot run, so they would not transfer to the device.
* **Consequences.** (+) The classification task is reproducible and the delineation is validated externally. (−) Results show ECG-pattern classification on clinical recordings, not prediction of post-discharge deterioration (TDR-013, L-02).
* **Evidence.** [dataset-selection-and-justification.md](../requirements/dataset-selection-and-justification.md), [feature-engineering.md §7](feature-engineering.md#7-delineation-validation-against-ptb-xl-12sl).

## TDR-026: Official stratified folds as the only partition

* **Context.** PTB-XL has 18,869 patients with 21,799 records. Random record-level splits would place one patient's records in several partitions.
* **Decision.** The official `strat_fold` is used unchanged: folds 1–8 train, fold 9 validation, fold 10 held-out test. For training records `cv_fold` equals the fold, so Phase 4 cross-validation is grouped by patient automatically. Fold 10 is not used for any preprocessing, threshold, quality-rule, feature or delineation decision.
* **Alternatives.** A new random grouped split: it would lose comparability with published PTB-XL results and add a seed-dependent choice.
* **Consequences.** (+) 0 patients cross partitions, for all records and for both cohorts. Results are comparable with the literature. (−) The fixed split is a single draw; Phase 4 reports cross-validation spread on folds 1–8 in addition to the test result.
* **Evidence.** `splits/split_manifest.{parquet,csv}`, QA check `patient_overlap_between_partitions`, tests in `test_labels_and_splits.py` and `test_ptbxl_real_data.py`.

## TDR-027: Binary MI target, likelihood threshold and two cohorts

* **Context.** PTB-XL statements are multi-label and carry likelihood values (for MI statements: 14, 15, 35, 50, 80 and 100). Treating every non-MI record as "healthy", or every MI mention as positive, would misdefine the task.
* **Decision.**
  * **Positive:** at least one statement of the official MI diagnostic class with likelihood ≥ 50. This threshold is a project decision: the annotator rated MI at least "possible".
  * **Negative:** at least one diagnostic statement and no MI statement at any likelihood.
  * **Unassigned:** MI statements only below 50 (1,335 records) or no diagnostic statement (411 records).
  * **Primary cohort:** MI against all eligible non-MI records, including other abnormal ECGs. 19,920 records: 4,132 MI and 15,788 non-MI.
  * **Sensitivity cohort:** MI against pure normal (NORM ≥ 50 and no other diagnostic statement). 13,042 records: 4,132 MI and 8,910 normal. It is a flagged subset, never the headline result.
  * Any-MI and strict (likelihood 100) variants are kept for Phase 4 sensitivity analyses.
* **Alternatives.** MI against NORM only: an easier, less realistic task. Likelihood ≥ 15: it would label "cannot be excluded" statements as MI.
* **Consequences.** (+) A realistic negative class: 40.2 % of negatives carry non-MI abnormalities. (−) Absence of an MI statement is not proof that MI is absent (L-33). 208 positives qualify only through subendocardial injury (`INJ*`) statements of the official MI class (L-35).
* **Evidence.** `labels/label_mapping_report.md`, 22 tests in `test_labels_and_splits.py`.

## TDR-028: Exclusion manifest and adult population eligibility

* **Context.** The brief forbids silent discards. The target population is adult post-discharge patients.
* **Decision.**
  * Every record removed from a cohort gets a row in `exclusions/exclusion_manifest.{parquet,csv}` with `ecg_id`, `patient_id`, fold, pathway, cohort, stage, reason code, all reasons and detail.
  * Records of patients under 18 years (133 in the primary cohort) are excluded as outside the target population. This rule was fixed before any signal processing.
  * Processing failures go to `exclusions/processing_failures.*` instead of stopping the run.
* **Consequences.** (+) Every absent record can be explained. The full run had 0 processing failures and 0 signal-stage exclusions. (−) None identified.
* **Evidence.** [dataset-selection-and-justification.md §8](../requirements/dataset-selection-and-justification.md#8-cohorts-inclusion-and-exclusion-criteria).

## TDR-029: Zero-phase Butterworth band-pass filter without a notch filter

* **Context.** At 100 Hz the Nyquist frequency is 50 Hz. Baseline wander must be removed without distorting the ST segment.
* **Decision.**
  * High-pass 0.5 Hz (order 2) and low-pass 40 Hz (order 4) Butterworth filters in second-order sections.
  * Offline filtering is zero phase (`sosfiltfilt`); the effective −3 dB band is 0.625–38.92 Hz.
  * No notch filter: 50 Hz sits exactly at Nyquist and 60 Hz is above it.
  * Streaming display and rhythm use causal filtering with carried state. Morphology features on the device use windowed zero-phase filtering (TDR-039).
  * Cut-offs at or above Nyquist and invalid sampling frequencies raise errors.
* **Alternatives.** 0.05 Hz high-pass (leaves respiratory wander in 10-s records); NeuroKit2 `ecg_clean` (its power-line stage becomes a two-sample average at 100 Hz).
* **Consequences.** (+) The ST effect was measured, not assumed (TDR-039). (−) The effective corner (0.625 Hz) is near the upper limit that the AHA recommendation permits for linear-phase filters; this summary requires manual verification against the full text.
* **Evidence.** [ecg-preprocessing-pipeline.md §3](ecg-preprocessing-pipeline.md#3-filter-design-tdr-029), 29 tests in `test_preprocessing.py`.

## TDR-030: Signal quality with hard failures and soft flags

* **Context.** Quality indices can also respond to genuine pathology. Excluding records on such indices would remove abnormal ECGs preferentially.
* **Decision.**
  * Each lead receives metrics, **hard failures** (missing samples, flat line, saturation, negligible amplitude) and **soft flags** (baseline wander, high-frequency noise, detector disagreement, low QRS-band power, implausible RR, clipping, insufficient beats).
  * Only hard failures remove data: they set that lead's features to missing. A record is excluded only when Pathway A has at least 4 unusable leads or Pathway B's single lead is unusable.
  * Kurtosis and skewness are reported but never used as flags.
  * Quality is compared by class before modelling.
* **Consequences.** (+) 0 records were excluded for quality. The class comparison showed that detector disagreement (12.7 % MI against 5.87 % non-MI on lead II) and low QRS-band power (4.08 % against 0.43 %) are class-dependent, so excluding on them would have biased the data. (−) The thresholds were not calibrated against an expert quality reference.
* **Evidence.** [ecg-preprocessing-pipeline.md §6](ecg-preprocessing-pipeline.md#6-signal-quality-assessment-tdr-030), `results/metrics/signal_quality_summary.json`.

## TDR-031: NeuroKit2 primary and Pan–Tompkins secondary R-peak detectors

* **Context.** Rhythm features and the beat-agreement quality index (bSQI) need two independent detectors.
* **Decision.** NeuroKit2's `neurokit` method is the primary detector; `pantompkins1985` is the secondary detector, used only for bSQI with a ±150 ms match tolerance. Detected peaks are refined to the largest absolute deflection within ±50 ms. Pathway A keeps consensus beats found in at least half of the usable leads within ±50 ms; Pathway B uses lead II's own peaks.
* **Alternatives.** `hamilton2002` as secondary: on 400 seeded training records it disagreed with the primary detector (bSQI < 0.8) in 26 % of leads, against 8 % for Pan–Tompkins.
* **Consequences.** (+) Established, cited detectors and a documented agreement index. (−) The development check is recorded in the `rpeaks.py` docstring, not as a separate artefact.
* **Evidence.** [ecg-preprocessing-pipeline.md §5](ecg-preprocessing-pipeline.md#5-r-peak-detection-tdr-031-tdr-032).

## TDR-032: Dominant-deflection polarity for R-peak detection

* **Context.** The `neurokit` detector keeps local maxima, so it missed beats in leads with a negative dominant QRS deflection (2 beats detected in lead III of ECG 16497 against 17 in lead I). Q waves and QS complexes are MI signs, so the failure was class-dependent.
* **Decision.** Each lead is presented to the detectors in its dominant-deflection polarity: the median over 2-s windows of the signed sample with the largest squared deviation. Feature extraction version 1.2.0 and the SQI method `ptbxl_offline_sqi_v2` include the change.
* **Alternatives.** Measured on 1,500 seeded training records against the 12SL ventricular rate: as recorded (2.63 % count failures), 1st/99th percentile extreme (1.06 %), keep the polarity with more beats (1.09 %, but more extra beats and it uses the detector's own output).
* **Consequences.** (+) Count failures fell from 2.63 % to 1.03 % and missed beats about four-fold; the class gap narrowed. (−) A smaller gap remains (L-32).
* **Evidence.** `python -m ml_engine.pipeline rpeak-polarity`, `results/metrics/rpeak_polarity_evaluation.json`.

## TDR-033: Two-stage, cached, resumable processing with bounded parallelism

* **Context.** Full extraction must fit the schedule on a 16 GB M2. It must survive interruption, and an expensive morphology stage must not block the baseline features.
* **Decision.**
  * Stage 1 (filtering, quality, time-domain, spectral and rhythm features) and stage 2 (morphology) are cached separately.
  * Records are processed in chunks of 250, each written atomically (temporary file and rename) before a `.done.json` marker. Interrupted runs resume from completed chunks.
  * Cache directory names include a hash of every output-affecting parameter, so a parameter change starts a new cache and never mixes results.
  * At most 4 `spawn` worker processes. Records are read one at a time; the waveform dataset is never loaded at once.
  * A 220-record smoke subset is written to an isolated directory.
* **Consequences.** (+) Full extraction in 316.8 s with 0 failures; a complete stage re-runs from the cache in seconds. (−) Superseded caches remain on disk until deleted deliberately.
* **Evidence.** [ecg-preprocessing-pipeline.md §9](ecg-preprocessing-pipeline.md#9-processing-architecture-and-performance-tdr-033-tdr-034), `test_pipeline_runner.py` (resumption and reproducibility tests).

## TDR-034: Versioned Parquet and CSV outputs with provenance metadata

* **Context.** Outputs must be traceable, efficient to load and inspectable by hand.
* **Decision.**
  * Outputs go to `datasets/processed/ptbxl/v1/` as Parquet (PyArrow), with a CSV copy of each table.
  * `metadata/processing_metadata.json` records the dataset version and DOI, the configuration and its hash, code versions, seed, timestamps, git commit and dirty state, record counts and SHA-256 checksums of every output.
  * Processed data is git-ignored; summary metrics and figures under `results/` are committed.
* **Consequences.** (+) Each feature row traces to `ecg_id` and `filename_lr`. (−) CSV copies double the disk use (acceptable at this size).
* **Evidence.** `metadata/processing_metadata.json`, `test_pipeline_runner.py`.

## TDR-035: Separate multi-lead and single-lead schemas with column roles

* **Context.** A 12-lead model must never be deployed on single-lead data, and identifiers or labels must never become model inputs.
* **Decision.**
  * Pathway A (397 features: per-lead prefixes such as `II__`, plus `rhythm__` and `global__`) and Pathway B (45 features, prefix `sl__`) have separate schemas and tables.
  * Every column has one role: `identifier`, `split`, `cohort`, `label_context`, `covariate`, `quality_context` or `feature`. Only `feature` columns are model inputs. Age and sex are covariates, which may enter a model only in an explicitly declared ablation.
  * A feature dictionary records name, description, unit, method, lead, missing-value behaviour, rationale and limitations.
* **Consequences.** (+) The schemas cannot be mixed, as checked by name, by role and statistically. (−) Phase 4 must load the schema to select inputs rather than using all columns.
* **Evidence.** `ml_ready/*schema*.json`, `metadata/feature_dictionary.*`, `test_features.py`, `test_feature_qa.py`.

## TDR-036: Median-beat delineation for morphology features

* **Context.** MI-relevant morphology (Q waves, R amplitude, ST deviation, T waves, QT) must be measured on 10-s, 100 Hz records without inventing values.
* **Decision.**
  * Measurements use a median beat (−250 to +550 ms, at least 3 beats; a lead is used only if its median beat correlation is at least 0.7).
  * QRS boundaries come from the smoothed spatial slope (Pathway A, leads I, II and V1–V6) or lead II's slope (Pathway B).
  * The baseline is the flattest 30-ms window in the 80 ms before QRS onset. The T search ends at min(J + 450 ms, J + 0.6 RR). T end uses the tangent method only where |T| ≥ 0.1 mV.
  * Values that cannot be measured are `NaN` with a recorded status.
* **Alternatives.** NeuroKit2 wavelet delineation per beat: less stable on noisy 100 Hz data, and harder to validate and explain.
* **Consequences.** (+) Interpretable, validated measurements. (−) 10-ms resolution, no P-wave duration or PR interval, and QT missingness from low T waves (L-30, L-32).
* **Evidence.** [feature-engineering.md §6](feature-engineering.md#6-morphology-features-tdr-036-tdr-038); the PR-baseline and T-window fixes came from ECG 957.

## TDR-037: Delineation calibration on training data and validation against PTB-XL+ 12SL

* **Context.** The QRS slope fraction strongly affects QRS duration. Tuning it on validation or test data would leak.
* **Decision.** The slope fraction (the only tuned parameter) was selected on 1,000 seeded training records by the lowest QRS-duration MAE against 12SL. Candidates 0.05–0.20 were tested and **0.08** was selected (MAE 6.46 ms). Agreement is reported on fold 9 only.
* **Consequences.** (+) Pathway A QRS MAE on fold 9 is 6.39 ms (83.2 % within 10 ms) and heart-rate MAE 1.08 bpm. QT has a −22.22 ms bias that is reported, not corrected. Agreement is similar for MI and non-MI. (−) 12SL is a reference algorithm, not ground truth (L-31).
* **Evidence.** [feature-engineering.md §7](feature-engineering.md#7-delineation-validation-against-ptb-xl-12sl), `results/metrics/delineation_validation_summary.json`.

## TDR-038: QRS plausibility gate

* **Context.** Every morphology value is referenced to the QRS boundaries. A failed delineation (QRS below 40 ms or above 200 ms) would contaminate every amplitude in the record.
* **Decision.** If QRS duration is outside 40–200 ms, every per-lead morphology value of that record becomes `NaN` with status `qrs_implausible`. This was introduced in feature extraction version 1.1.0.
* **Consequences.** (+) 175 Pathway A and 229 Pathway B records are gated rather than carrying misleading values. (−) Genuinely very wide QRS complexes would also be gated; none is expected above 200 ms in this dataset.
* **Evidence.** [feature-engineering.md §6.4](feature-engineering.md#64-delineation-outcome-on-all-21799-records).

## TDR-039: Measured ST-segment effect of filtering and windowed zero-phase filtering on the device

* **Context.** An aggressive or causal high-pass filter can distort the ST segment, which is central to MI.
* **Decision.**
  * The ST effect of candidate filters was measured against a 0.05 Hz zero-phase reference on 600 seeded training records.
  * The pipeline filter (0.5 Hz zero-phase) changed the ST-J0 category in 4.21 % of lead measurements, about the same as no high-pass (4.36 %). A single-pass causal 0.5 Hz filter changed it in 31.98 %.
  * The device will therefore use windowed zero-phase filtering for morphology features (buffer 10 s, then `sosfiltfilt`); causal filtering is for display and rhythm only.
* **Consequences.** (+) The filter choice is evidence-based and the device design is fixed before implementation. (−) Feature latency is at least one 10-s window. The windowed pathway is not yet implemented (L-34).
* **Evidence.** [ecg-preprocessing-pipeline.md §4](ecg-preprocessing-pipeline.md#4-effect-of-filtering-on-st-segment-morphology-tdr-039), `results/metrics/st_filter_analysis.json`.

## TDR-040: Short-record heart-rate variability features with caveats

* **Context.** Standard heart-rate variability (HRV) needs at least 5-min recordings (Task Force, 1996). PTB-XL records last 10 s, typically about 11 beats.
* **Decision.** Only short-record rhythm descriptors are computed: RR mean, median, SDNN-like, RMSSD-like and coefficient of variation, with at least 5 RR intervals for variability and 3 for basic values. Frequency-domain HRV (LF, HF) is neither computed nor claimed.
* **Consequences.** (+) The descriptors capture irregular rhythm. (−) They are not equivalent to clinical HRV measures and must not be interpreted as such (L-29).
* **Evidence.** [feature-engineering.md §5](feature-engineering.md#5-rhythm-features-tdr-040).

## TDR-041: Multimodal interfaces without fabricated pairing

* **Context.** PTB-XL has no SpO₂, temperature or activity data. Joining it with independently sourced sensor values would create fabricated patients.
* **Decision.**
  * `ml_engine/multimodal/` provides typed, provenance-carrying interfaces only.
  * Public-dataset windows may carry only ECG-derived modalities and may only be replayed.
  * `assert_supervised_multimodal_training_allowed` rejects every supervised multimodal training set until paired physical-sensor data exists under an approved protocol.
  * The early-warning engine will combine ECG output and sensor context with documented rule-based logic.
* **Consequences.** (+) Scientific validity is protected by code, not just by policy. (−) No supervised multimodal model is possible in this project without new, approved paired data.
* **Evidence.** [feature-engineering.md §10](feature-engineering.md#10-multimodal-interfaces-and-the-no-pairing-rule-tdr-041), 40 tests in `test_multimodal.py`.

## TDR-042: Feature quality assurance on training data only

* **Context.** Data-driven decisions such as removing features, choosing thresholds or imputing values must not see validation or test data.
* **Decision.**
  * `feature_qa.py` runs 57 checks per pathway: 18 structural and leakage checks and 39 physiological ranges.
  * Missingness, correlation and leakage screens use the training partition only.
  * The leakage screen flags any feature whose rank-biserial correlation with the label (Cliff's delta, via Mann–Whitney U) exceeds 0.95 in magnitude, or whose Spearman correlation with an identifier exceeds 0.95.
  * Imputation, scaling, oversampling and supervised feature selection are left to the Phase 4 training pipeline.
* **Consequences.** (+) A: 56 pass, 1 warning. B: 55 pass, 2 warnings. 0 failures. Maximum label separation 0.5196 (A) and 0.5185 (B). (−) Warnings are recorded, not resolved (L-40); redundancy is not removed (L-39).
* **Evidence.** `reports/feature_validation_report.json`, 19 tests in `test_feature_qa.py`.

## TDR-043: Deterministic, accessible research figures

* **Context.** Figures must be reproducible, honest and readable by colour-blind readers.
* **Decision.**
  * Every plotted number is read from versioned outputs or recomputed with the pipeline's own functions. Recomputed values are checked against stored outputs, and a mismatch is an error.
  * Class-conditional plots use the training partition only.
  * Representative records are drawn with a seeded generator from documented eligibility pools sorted by `ecg_id`. Their IDs and rules are recorded in `representative_records.json`.
  * Okabe–Ito colours are used. Each figure is written as 300 dpi PNG and SVG without timestamps.
  * No figure reports classification performance.
* **Consequences.** (+) Re-runs are byte-reproducible and examples are not cherry-picked. (−) A seeded example may be less visually typical than a hand-picked one.
* **Evidence.** `results/figures/phase2/`, `results/figures/phase3/`, `figure_manifest.json`, 8 tests in `test_reports_figures.py`.

## TDR-044: Demographic cleaning rules

* **Context.** PTB-XL codes ages above 89 as 300 for de-identification. Height and weight are mostly missing.
* **Decision.**
  * Age 300 becomes 90 with `age_censored = True` (293 records).
  * Sex keeps the PTB-XL coding (0 male, 1 female).
  * Height and weight are not used.
  * Age and sex are stored as covariates, never as features.
* **Consequences.** (+) No implausible age remains; confounding by age and sex can be analysed in Phase 4 (L-36). (−) Ages above 89 are collapsed to 90.
* **Evidence.** [dataset-selection-and-justification.md §9](../requirements/dataset-selection-and-justification.md#9-demographics-and-cleaning-rules-tdr-044), `test_labels_and_splits.py`.

## TDR-045: Frozen authorisation gate before any model training

* **Context.** Phase 4 training is irreversible in the scientific sense: once fold 10 is opened, threshold and model selection cannot honestly be changed. The readiness gate had to pass and the configuration change had to be explicit and recorded.
* **Decision.** `config/phase4_readiness.json` records `status: TRAINING_AUTHORISED`, `run_training: true`, `authorised_at: 2026-12-18T18:03:13+0530` and the authorisation scope. `scripts/run_phase4.py` refuses to train unless these fields are present. The read-only gate was rerun after authorisation and its output saved in `documentation/evidence/phase2-phase3/training_authorisation_gate.txt`.
* **Consequences.** (+) Training cannot begin accidentally or without an auditable gate result. (−) Any subsequent protocol change needs a new authorisation record and a new experiment ID.
* **Evidence.** `config/phase4_readiness.json`, `documentation/evidence/phase2-phase3/training_authorisation_gate.txt`, 7 tests in `tests/test_phase4_readiness.py`.

## TDR-046: Patient-grouped folds and training-only preprocessing inside the estimator

* **Context.** Multiple recordings per patient, missing values and class imbalance can leak information if preprocessing or resampling sees validation/test rows.
* **Decision.** The loader exposes train and validation by default and asserts patient separation. Median imputation with missingness indicators, conditional scaling, samplers and imbalance weights are inside each pipeline fitted by `GridSearchCV`/`RandomizedSearchCV` on the current grouped training fold. The fitted pipeline itself is the deployment artifact.
* **Consequences.** (+) Validation and test rows are transformed, never used to fit a transformation. (−) Each search candidate repeats preprocessing, increasing training time.
* **Evidence.** `ml_engine/models/data.py`, `ml_engine/models/pipelines.py`, `tests/ml_engine/test_phase4_models.py`.

## TDR-047: Bounded searches, restricted SMOTE and no random MLP early stopping

* **Context.** Exhaustive tuning is infeasible, interpolating clinical ECG features can be physiologically implausible, and scikit-learn MLP `early_stopping=True` splits records randomly and can separate recordings from one patient.
* **Decision.** Two bounded profiles (`fast` for demonstration, `extended` for the following research week) are frozen in `config/`. SMOTE is available only to the linear reference model. RF, XGBoost and MLP compare passthrough, class weighting and random oversampling of real records. MLP early stopping is disabled and convergence is recorded without a validation split.
* **Consequences.** (+) Honest, reproducible and bounded optimisation. (−) Results are not a claim of globally optimal hyperparameters; MLPs may train longer.
* **Evidence.** `config/phase4_fast.json`, `config/phase4_extended.json`, `ml_engine/models/pipelines.py`, `tests/test_phase4_readiness.py`.

## TDR-048: Fold-9 threshold rule and sealed fold 10

* **Context.** Choosing a threshold or model after seeing fold-10 results would convert the held-out set into a validation set.
* **Decision.** Thresholds are selected on fold 9 only. Candidates must have recall ≥ 0.85, specificity ≥ 0.10 and predicted-positive rate ≤ 0.90; among eligible candidates the rule maximises ROC-AUC, then specificity, average precision, F1, speed and interpretability rank. The manifest and artifact checksums are frozen before `evaluate` can load fold 10. A strict-scoring fallback is recorded if no candidate meets all targets, and shortfalls are reported rather than hidden.
* **Consequences.** (+) The final numbers remain an honest held-out estimate. (−) If the target is unmet, the project must report that instead of retuning on test data.
* **Evidence.** `ml_engine/evaluation/thresholds.py`, `scripts/run_phase4.py` (`freeze`, `evaluate`, `verify_manifest`), `config/phase4_readiness.json`.

## TDR-049: Training-fold out-of-fold Platt calibration and patient-clustered uncertainty

* **Context.** Validation/test labels must not influence calibration, and repeated recordings from one patient violate an independent-record bootstrap assumption.
* **Decision.** Platt scaling is fitted on out-of-fold training predictions; validation and test probabilities are only transformed. Reliability diagrams use 10 bins. Confidence intervals resample whole patients with 200 (fast) or 1,000 (extended) repetitions; paired model comparisons resample the same patient IDs. Single-class resamples report an undefined interval rather than a fabricated value.
* **Consequences.** (+) Calibration and uncertainty respect the patient unit. (−) Some subgroup cells have undefined uncertainty and are labelled as such.
* **Evidence.** `ml_engine/evaluation/calibration.py`, `ml_engine/evaluation/bootstrap.py`, `tests/ml_engine/test_phase4_models.py`.

## TDR-050: Checksummed inference artifact and Phase 5 explainability readiness

* **Context.** A model that silently changes, receives an unexpected schema, or computes its own preprocessing statistics is unsafe for research reuse and invalidates reported metrics.
* **Decision.** Frozen artifacts store the fitted pipeline, exact feature order, threshold, calibration and metadata, with a SHA-256 checked on load. `Phase4InferenceService` returns structured errors and timing, and rejects forbidden columns. SHAP background records are sampled from training data only; LIME uses the frozen prediction function. No explanation result is reported before Phase 5 executes it.
* **Consequences.** (+) Inference reproduces the evaluated pipeline; explanation inputs cannot leak validation/test rows into the background. (−) Artifact binaries are excluded from Git and must be regenerated from the documented command.
* **Evidence.** `ml_engine/models/artifact.py`, `ml_engine/inference/phase4.py`, `ml_engine/explainability/readiness.py`.

## TDR-051: Phase 5 SHAP/LIME explanation scope and output space
* **Date.** 2026-12-19.
* **Status.** Accepted (fast demonstration profile executed).
* **Context.** Frozen Phase 4 models are tree ensembles (XGBoost, Random Forest) with training-fold preprocessing and post-hoc Platt calibration. Explanations must be faithful to deployed behaviour but also auditable.
* **Decision.** Use TreeSHAP interventional explanations in uncalibrated positive-class probability space for additivity checks; also report calibrated deployed score and thresholded class. Use training-only background samples. Use LIME Tabular on transformed features with recorded perturbation settings. Validation fold 9 used only for exploratory explanations; test fold 10 not used.
* **Consequences.** SHAP additivity can be checked directly against estimator probabilities. LIME may diverge locally (observed for clinical model) and is treated as directional local surrogate evidence, not fidelity proof.

## TDR-052: Python MQTT simulator with real PTB-XL replay and preserved message identity

* **Status.** Accepted (software demonstration path). Firmware hardware path remains unverified.
* **Context.** Phase 7 needed a reproducible wearable-like data source for the local MQTT/backend pipeline without claiming physical sensor deployment. The system also needed a safe way to exercise ECG inference using real PTB-XL data while keeping provenance explicit.
* **Decision.**
  * Implement `wearable/simulator/` as a Python paho-mqtt publisher to the local broker (`127.0.0.1:1883` default). The simulator never writes to the database directly.
  * Publish contract-shaped vitals/heartbeat/status/ecg/backfill messages with explicit `device_id`, `boot_id`, per-stream `seq`, timestamps, and data-origin labels.
  * Use QoS 1 publishes and a retained LWT/offline status for the simulator path; record JSONL publish evidence when requested.
  * Generate **synthetic vitals** (`data_origin=simulated`) for scenarios A-G and load **real PTB-XL ECG replay** windows through `backend.services.ecg.load_ptbxl_replay_window(ecg_id)` (`data_origin=public_dataset`, replay). Demo evidence uses `ecg_id=3` (stable below-threshold) and `ecg_id=17` (elevated above-threshold).
  * Preserve identity for interruption/backfill: local JSONL buffer keeps original payload identities; vitals replay is published to `.../backfill/vitals` with `delivery_mode=backfill`. Backend dedupe on `(device_id, boot_id, stream, seq)` is the persistence safety net.
  * Missing-sensor scenarios emit `null` values and explicit `missing_reason`/sensor availability; no fabricated normal readings.
* **Alternatives.** Direct DB inserts (bypasses MQTT contract). Synthetic ECG only (loses genuine PTB-XL signal path). QoS 0 only in simulator (weaker delivery evidence for demo).
* **Consequences.** (+) Reproducible local end-to-end demo over the real MQTT contract. (+) Provenance is explicit: simulated vitals and public PTB-XL ECG are not synchronised real-patient data. (−) Software simulator does not validate radio/power/electrode/sensor behaviour. (−) QoS 1 is at-least-once, so dedupe remains mandatory.
* **Evidence.** `wearable/simulator/*`, `scripts/demo_phase7_phase8.py`, `results/metrics/phase7_phase8/demo_latency.json`, `tests/wearable/test_phase7.py` (6 passed, reported).

## TDR-053: Firmware source uses PubSubClient QoS 0 and raw ADC ECG is outside the inference boundary

* **Status.** Accepted for firmware source boundary; **hardware verification pending/not executed**.
* **Context.** ESP32 firmware source was prepared for future bench work, but no toolchain/board/sensors were available in the workspace. The firmware's natural ECG output is raw ADC counts, while the frozen ML pipeline expects calibrated mV PTB-XL-compatible input.
* **Decision.**
  * Keep firmware modular (`wearable/firmware/src/*`) with local-only config/pin-map templates and no committed secrets.
  * Use PubSubClient for MQTT in the firmware source. Current code publishes status/heartbeat/vitals/ecg as QoS 0 messages; status is retained and an LWT offline status is configured.
  * Treat firmware ECG as `adc_counts` / `RAW_ADC_NOT_INFERENCE_INPUT`. Raw ADC-count ECG is not accepted by the calibrated-mV inference path and must not be presented as PTB-XL-equivalent or model-ready.
  * Require explicit calibration/lead validation before any firmware ECG is considered for inference. The genuine Phase 7/8 inference path remains calibrated PTB-XL mV replay persisted by MQTT and explicitly inferred via API.
* **Alternatives.** Claim firmware readiness without toolchain/hardware evidence (rejected). Convert ADC counts heuristically for inference (unsafe/unvalidated). Run inference in MQTT ingestion path (rejected; breaks safety/audit boundary).
* **Consequences.** (+) Clear safety boundary prevents invalid raw ADC data from entering the frozen model. (+) Honest build status avoids overclaiming. (−) Firmware QoS 0 is weaker than simulator QoS 1; backend dedupe/identity rules are still required. (−) No compile/upload/sensor evidence exists until hardware/toolchain work is performed.
* **Evidence.** `wearable/firmware/BUILD_STATUS.md` (`NO_PLATFORMIO`, `NO_ARDUINO_CLI`, compile/upload NOT EXECUTED), `wearable/firmware/src/mqtt_client.cpp`, `backend/services/ecg.py`, `backend/mqtt_ingest.py`.

## TDR-054: Stored-ECG inference is an explicit authenticated API action

* **Status.** Accepted.
* **Context.** MQTT ingestion receives ECG packets asynchronously. Running model inference inside MQTT callbacks/workers would couple network ingest to heavyweight ML, complicate failure handling, and weaken auditability. The system also needs a demonstrable "real ECG -> stored record -> frozen model" path.
* **Decision.**
  * MQTT subscriber persists ECG recordings (`processing_status=received`) and performs no AI inference.
  * Expose `POST /api/v1/ecg/<recording_id>/infer` (clinician/admin, patient access enforced) as the only stored-record inference trigger.
  * The route requires explicit `pathway` and `model_id` (no inference model guessing), validates calibrated mV waveform/units/leads/sampling/schema via the Phase 3 pipeline, runs the frozen Phase 4 model, persists prediction + preprocessing/feature/model timing metadata, and writes an audit record.
  * `GET /api/v1/ecg/<recording_id>` exposes stored recording metadata for inspection without side effects.
* **Alternatives.** Infer automatically in MQTT worker (rejected). Infer on every GET (unsafe side effect). Accept raw ADC firmware samples for the same path (rejected until calibration exists).
* **Consequences.** (+) Auditable, role-controlled inference boundary. (+) Ingestion remains idempotent and lightweight. (−) Demo requires an explicit API step after ECG persistence. (−) Only calibrated mV recordings compatible with the frozen schema can be inferred.
* **Evidence.** `backend/routes/recordings.py`, `backend/mqtt_ingest.py`, `backend/services/ecg.py`, `scripts/demo_phase7_phase8.py`, `results/metrics/phase7_phase8/demo_latency.json`.

## TDR-055: Versioned contextual monitoring policy with reason-coded non-clinical events

* **Status.** Accepted (research demonstration policy).
* **Context.** Phase 8 needed patient/device/model context to be actionable in a UI without converting the frozen PTB-XL MI-proxy classifier into a fake clinical deterioration or triage system.
* **Decision.**
  * Use a versioned JSON policy (`config/contextual_policy.json`, `cardiomon-contextual-research@1.0.0`, v1.0.0) validated on load; invalid policy fails closed.
  * Evaluate context with a pure engine (`evaluate`) over an already-computed frozen prediction and telemetry/device/symptom context. Findings are reason-coded (`ECG_SCORE_ABOVE_FROZEN_THRESHOLD`, `ECG_SIGNAL_INSUFFICIENT`, `PHYSIOLOGICAL_DATA_MISSING`, `SENSOR_DISCONNECTED`, `MONITORING_DATA_STALE`, `DEVICE_CONNECTIVITY_INTERRUPTION`, `BATTERY_LOW`, `SYMPTOM_REQUIRES_REVIEW`).
  * Persist alerts/notifications/audit transitions through `evaluate_and_persist()`. Repeated events within cooldown update the active alert; repeats may escalate workflow priority up to high but never to automatic critical.
  * Manual resolution is explicit. Auto-resolution is allowed only for eligible non-ECG contextual categories when requested and records "no clinical recovery is inferred". ECG classification alerts are not auto-resolved by recovery.
  * Keep separation explicit: SHAP/LIME explains model behaviour; contextual reasons explain monitoring workflow events. No combined clinical risk probability, no diagnosis, no emergency triage decision.
* **Alternatives.** Hard-coded thresholds in Python (less auditable). Single combined "risk score" (scientifically misleading). Auto-close all alerts on normal readings (unsafe clinical implication).
* **Consequences.** (+) Transparent, auditable, demo-friendly monitoring behaviour. (+) Preserves research honesty and frozen-model boundary. (−) Rule thresholds are demonstration parameters, not clinically validated. (−) Patient-safe messaging still requires careful UI wording.
* **Evidence.** `config/contextual_policy.json`, `backend/services/contextual/policy.py`, `backend/services/contextual/engine.py`, `backend/services/contextual/service.py`, `backend/routes/contextual.py`, `scripts/demo_phase7_phase8.py`, `tests/backend/test_phase8.py` (8 passed, reported), combined Phase 8+6 (22 passed, reported).
