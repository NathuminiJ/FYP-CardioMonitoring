# Installation and Run Guide

This guide sets up the Phase 1 development environment from a fresh clone on macOS and checks that every component works. Every command here was executed on the reference machine. Expected outputs are quoted from the [Phase 1 testing report](../testing/phase1-testing-report.md).

> **Safety and scope.** This is a research prototype, **not a medical device**. All services bind to the local machine (127.0.0.1) only. Do not expose them to a network, and do not connect the wearable sensors to a person without the safety checks and ethics approval described in [`security-privacy-ethics.md`](../architecture/security-privacy-ethics.md).

## 1. Prerequisites

Reference machine: macOS 26.6.1, Apple M2 (arm64), 16 GB RAM. Disk usage measured on that machine:
- project-local dependencies about 1.3 GB (`.venv` 947 MB, Laravel `vendor` and `node_modules` 164 MB, Flutter build output and cache 217 MB)
- the Flutter SDK 3.8 GB
- the other Homebrew packages about 0.3 GB
- the PTB-XL 100 Hz data 611 MB

Xcode and an iOS simulator runtime need considerably more.

| Tool | Version verified | Install | Notes |
|---|---|---|---|
| Homebrew | 7.0.18 | <https://brew.sh> | Required by the setup script |
| Xcode and Command Line Tools | Xcode 27.2, CLT 26.6 | App Store / `xcode-select --install` | Needed for native iOS only |
| Python | 3.11.18 | `brew install python@3.11` | The project uses `.venv`; the system Python 3.9 can run the dataset downloader only |
| PHP and Composer | 8.6.1 / 2.11.4 | `brew install php composer` | Cardio Track |
| Node.js and npm | v24.23.0 / 11.21.3 | <https://nodejs.org> or Homebrew | Cardio Track front-end build |
| Flutter (Dart) | 3.50.1 (3.14.0) | `brew install --cask flutter` | Heart Guard |
| Mosquitto | 2.1.4 | `brew install mosquitto` | MQTT broker |
| libomp | 23.1.8 | `brew install libomp` | **Required by XGBoost on macOS** |
| CocoaPods | 1.17.0 | `brew install cocoapods` | iOS plug-ins |
| Google Chrome | any current | <https://www.google.com/chrome/> | Flutter web debugging (optional) |

To check what is installed (read-only):

```bash
scripts/verify_environment.sh
```

The script exits 0 when every required tool is present. Known Phase 1 blockers are reported as **warnings**, not failures (§7).

## 2. Install project dependencies

```bash
scripts/install_dependencies.sh               # project-local dependencies only
scripts/install_dependencies.sh --with-brew   # also install missing Homebrew packages (no sudo)
scripts/install_dependencies.sh --only python # one component: python | dashboard | flutter
```

What it does. Everything stays inside the workspace unless you pass `--with-brew`:

| Component | Steps |
|---|---|
| python | Creates `.venv` with Python 3.11; installs the exact versions in `requirements-lock.txt`; runs `pip check`; creates `.env` with random secrets and mode 0600 |
| dashboard | `composer install`; creates `cardio-track/.env` and `APP_KEY` with mode 0600; creates the SQLite file and runs migrations; `npm ci`; Vite production build |
| flutter | `flutter pub get` in `heart_guard/` |

The script **never uses `sudo`**. It detects completed steps and skips them, so it is safe to rerun. A rerun on an installed machine finished in 8 s without changing anything.

To verify the Python environment (imports, `pip check` and library smoke checks on synthetic data):

```bash
.venv/bin/python scripts/verify_python_env.py
```

Expected: 27 `[PASS] import …` lines, `[PASS] pip check: No broken requirements found.`, 6 passing smoke checks and `Overall: PASS`. The smoke checks run on synthetic data and are functional checks, not experimental results.

### Configuration

| File | Purpose | Created by |
|---|---|---|
| `.env` (from `.env.example`) | Backend host, port, secrets, database URL, CORS allow-list, MQTT settings, dataset path, random seed | `scripts/create_env.py` (called by the install script) |
| `cardio-track/.env` | Laravel settings; `CARDIOMON_API_BASE_URL` and `CARDIOMON_API_TIMEOUT_SECONDS` point the dashboard at the backend | install script |
| `HEART_GUARD_API_BASE_URL` (build-time `--dart-define`) | Backend URL compiled into the Flutter app; default `http://127.0.0.1:5001/api/v1` | `scripts/start_heart_guard_web.sh` |

Never commit either `.env` file. Both are excluded by `.gitignore`.

## 3. Download the PTB-XL dataset

PTB-XL 1.0.3 is published by PhysioNet under CC BY 4.0. The script downloads the metadata and the **100 Hz** recordings only, never the 500 Hz set. It verifies every file against the official `SHA256SUMS.txt`, and you can interrupt and rerun it safely.

```bash
scripts/download_ptbxl.sh --scope metadata   # metadata only, a few minutes
scripts/download_ptbxl.sh --background       # metadata + records100, detached
tail -f logs/ptbxl_download.log              # follow progress
scripts/verify_ptbxl.sh --quick              # presence and record counts (seconds)
scripts/verify_ptbxl.sh                      # full SHA-256 verification
```

The data goes to `datasets/raw/ptb-xl/1.0.3/` (git-ignored). Provenance and verification reports go to `datasets/metadata/`. On the reference machine, records100 took 126.5 min (536.3 MB) over a slow connection. The full verification reported 43,605/43,605 files and 0 checksum mismatches. **You do not need to wait for the download to finish before working on other components.**

## 4. Start the services

```bash
scripts/start_all.sh     # broker → backend → dashboard → web app, detached
scripts/status.sh        # listeners plus the live backend health document
scripts/stop_all.sh      # stop everything (or: scripts/stop_all.sh backend)
```

| Service | Address | Individual start script |
|---|---|---|
| Mosquitto MQTT broker | `mqtt://127.0.0.1:1883` (loopback only) | `scripts/start_mqtt.sh [--background]` |
| Flask backend API | <http://127.0.0.1:5001/api/v1/health> | `scripts/start_backend.sh [--background]` |
| Cardio Track dashboard | <http://127.0.0.1:8000> | `scripts/start_dashboard.sh [--background]` |
| Heart Guard (Flutter Web) | <http://localhost:3000> | `scripts/start_heart_guard_web.sh [--background] [--rebuild] [--dev]` |

Logs are written to `logs/` and PID files to `.run/`. Both are git-ignored. The same actions are available as VS Code tasks: open the Command Palette, run *Tasks: Run Task*, and pick *Start: all services*, *Status: services*, *Test: all components* and so on.

Port 5000 is not used because macOS ControlCenter (AirPlay Receiver) occupies it.

## 5. Verify the installation

```bash
curl -s http://127.0.0.1:5001/api/v1/health | python3 -m json.tool
scripts/run_tests.sh                     # all components; integration needs running services
scripts/run_tests.sh python              # or: dashboard | flutter | integration
.venv/bin/python scripts/mqtt_pubsub_test.py --count 20 --qos 1
```

Expected results:
- The health document reports `"status": "healthy"` and `"version": "0.1.0"`, with `database` and `mqtt_broker` checks `up`.
- `run_tests.sh` reports **11/11 PASS**. Integration checks show **SKIP**, never PASS, if a service is not running.
- The MQTT test reports 20/20 messages received in order.

Then open <http://127.0.0.1:8000> and <http://localhost:3000>. Both pages should show the live backend status and a latency chart.

## 6. Native iOS (Heart Guard)

Native iOS needs two administrator steps that this project's scripts deliberately do not run:

```bash
sudo xcodebuild -runFirstLaunch          # completes Xcode first-launch tasks (asks for your password)
xcodebuild -downloadPlatform iOS         # installs the iOS platform and simulator runtime (several GB)
xcrun simctl list devices available      # confirm a simulator exists
cd heart_guard && flutter run -d "<simulator name or id>"
```

Until both steps are done, `flutter build ios --simulator` fails with `IDESimulatorFoundation` / `CoreSimulator.framework` errors. Flutter Web on port 3000 is the verified fallback. Inside the iOS simulator, `127.0.0.1` refers to the Mac, so the default backend URL works there.

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `mosquitto: command not found` in a new terminal | `/opt/homebrew/sbin` is not on the login `PATH` (macOS `/etc/paths.d/homebrew` adds only `/opt/homebrew/bin`) | Use the project scripts, which add it automatically, or add `/opt/homebrew/sbin` to your shell profile |
| `import xgboost` fails: `Library not loaded: @rpath/libomp.dylib` | OpenMP runtime missing | `brew install libomp` |
| Backend start-up takes about 35 s, or curl times out | Slow reverse-DNS lookups. The project's `LocalDevServer` avoids them; this only happens if you start Flask some other way | Use `scripts/start_backend.sh` |
| `Address already in use` on 5001, 8000, 3000 or 1883 | A previous instance is still running | `scripts/status.sh`, then `scripts/stop_all.sh` |
| Dashboard shows "The backend API is unreachable." | Backend not running, or the wrong `CARDIOMON_API_BASE_URL` | `scripts/start_backend.sh --background` and check `cardio-track/.env` |
| Heart Guard shows an error with *Retry* | Backend not running, or the browser origin is missing from `CORS_ALLOWED_ORIGINS` | Start the backend; check `.env` |
| `flutter build ios` fails with `IDESimulatorFoundation` | Xcode first launch and iOS platform not installed | §6 |
| `verify_ptbxl.sh` reports missing files | Download incomplete | Rerun `scripts/download_ptbxl.sh`; it resumes and skips verified files |
| Mosquitto warns that a password or key file's group or owner is wrong (authenticated device configuration, Phase 3) | Files created under macOS `/tmp` inherit the `wheel` group | Create them in `infrastructure/mqtt/secrets/` with owner-only permissions, as described in the [MQTT README](../../infrastructure/mqtt/README.md) |

## 8. Uninstall and clean up

All project state is inside the workspace. To remove the local environment, stop the services (`scripts/stop_all.sh`) and delete the git-ignored directories:

- `.venv/`
- `cardio-track/vendor/` and `cardio-track/node_modules/`
- `heart_guard/build/`
- `logs/` and `.run/`
- `datasets/raw/`, which removes the dataset

Homebrew packages can be removed with `brew uninstall <formula>`.
