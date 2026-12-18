# Heart Guard: patient application

Heart Guard is the patient application of the CardioMonitoring research prototype. It is built with Flutter 3.50.1 and Dart 3.14.0, targets native iOS, and uses Flutter Web as the demonstration fallback.

> **Research prototype, not a medical device.** In Phase 1 the app shows system health only. It shows no patient or physiological data.

| | |
|---|---|
| Bundle identifier (iOS) | `lk.apiit.cb012526.heartGuard` |
| App version | `0.1.0+1` (`pubspec.yaml`) |
| Platforms | iOS (`ios/`) and web (`web/`) only. Android is outside the project scope. |
| Packages | http 1.7.0, provider 6.1.6, fl_chart 1.3.2, intl 0.20.3, and material_ui 1.14.0 (the official Flutter Material library, added by the Flutter 3.50 app template) |

## Status

| | Status |
|---|---|
| System-status screen showing live backend health, a check-latency chart (fl_chart), pull-to-refresh, and a Retry button when the backend is unreachable | **IMPLEMENTED** (Phase 1, verified on Flutter Web) |
| Native iOS build and simulator run | **BLOCKED**. Xcode first-launch tasks and the iOS platform need administrator rights (see [PROJECT_STATUS.md](../PROJECT_STATUS.md), U1). |
| Patient authentication, profile, device association and connectivity, monitoring, history, notifications, symptoms, weight, patient-friendly explanations, privacy and consent, settings | **PLANNED** (Phases 2–3) |

## Structure

| Path | Role |
|---|---|
| `lib/main.dart`, `lib/app.dart` | Entry point; Provider wiring |
| `lib/config/app_config.dart` | Reads `API_BASE_URL` at build time (default `http://127.0.0.1:5001/api/v1`) |
| `lib/services/health_api.dart` | `GET {API_BASE_URL}/health` client; parses the standard response envelope and reports failures as `ApiException` |
| `lib/models/backend_health.dart` | Typed health report |
| `lib/state/backend_health_controller.dart` | `ChangeNotifier`. A failed refresh **clears** the previous report, so stale status is never shown as current. |
| `lib/screens/system_status_screen.dart` | The status screen |
| `lib/widgets/latency_chart.dart`, `lib/widgets/axis_scale.dart` | Latency chart and axis scaling |

## Run

Start the backend first (`scripts/start_backend.sh`). Then run these commands from the repository root:

```bash
scripts/start_heart_guard_web.sh                # release web build served on http://localhost:3000
scripts/start_heart_guard_web.sh --background   # detached; stop with scripts/stop_all.sh
scripts/start_heart_guard_web.sh --rebuild      # force a fresh build (after code or version changes)
scripts/start_heart_guard_web.sh --dev          # flutter run -d web-server with hot reload
```

The backend URL is compiled into the build. To change it, set `HEART_GUARD_API_BASE_URL` for the script, or pass `--dart-define=API_BASE_URL=…` to `flutter run`. The backend's `CORS_ALLOWED_ORIGINS` must include the web origin. The defaults in `.env.example` include `http://localhost:3000` and `http://127.0.0.1:3000`.

Web builds use `--no-web-resources-cdn`, so CanvasKit and the Roboto font are served locally. Two checks back this up:

* A Chrome network log of the current screen recorded no third-party requests ([`ui_network_check.txt`](../documentation/evidence/phase1/ui_network_check.txt)).
* The app rendered identically with external DNS blocked ([development log](../documentation/evidence/development-log.md), step 64).

Glyphs outside Roboto, such as emoji or non-Latin scripts, would still make the engine fetch fallback fonts from Google Fonts. New screens should avoid them or bundle the fonts (TDR-016).

Once the iOS blocker is cleared, run on iOS with:

```bash
flutter build ios --simulator   # blocked until the Xcode first-launch tasks and the iOS platform are installed
```

## Test

Run these commands in this directory:

```bash
flutter analyze
flutter test   # 15 tests: API parsing and errors, controller state, axis scaling, widget states
```

`scripts/run_tests.sh` also runs these checks and probes the running web build. Installation and troubleshooting are covered in the [installation guide](../documentation/user-guide/installation-guide.md).
