# Development environment report

Generated 2026-12-18T03:38:33Z by `scripts/verify_environment.sh` (read-only inspection).

| Item | Status | Detail |
|---|---|---|
| macOS | OK | 26.6.1 (build 25G76) |
| CPU architecture | OK | arm64 — Apple Silicon (Apple M2) |
| Memory | OK | 16 GB |
| Disk (project volume) | OK | 64Gi free of 228Gi |
| Xcode | OK | Xcode 27.2 Build version 27B52 (/Applications/Xcode.app/Contents/Developer) |
| Command Line Tools | OK | 26.6.0.0.1781586589 |
| Xcode first launch | WARN | incomplete — run: sudo xcodebuild -runFirstLaunch |
| iOS Simulator | WARN | CoreSimulator missing — run: sudo xcodebuild -runFirstLaunch |
| CocoaPods | OK | 1.17.0 |
| Homebrew | OK | Homebrew 7.0.18 at /opt/homebrew |
| Homebrew sbin on PATH | WARN | no — the mosquitto broker lives there; add eval "$(/opt/homebrew/bin/brew shellenv)" to ~/.zprofile (project scripts add it automatically) |
| Git | OK | git version 2.56.1 |
| Python 3.11 | OK | Python 3.11.18 |
| System python3 | OK | Python 3.9.6 |
| Project .venv | OK | Python 3.11.18 at .venv |
| Node.js | OK | v24.23.0 |
| npm | OK | 11.21.3 |
| PHP | OK | PHP 8.6.1 |
| Composer | OK | Composer version 2.11.4 2026-12-09 16:36:26 |
| Laravel (cardio-track) | OK | Laravel Framework 13.48.0 |
| Flutter | OK | Flutter 3.50.1 • channel stable • https://github.com/flutter/flutter.git |
| Dart | OK | Dart SDK version: 3.14.0 (stable) (Wed Nov 4 16:28:39 2026 -0800) on "macos_arm64" |
| Mosquitto | OK | mosquitto version 2.1.4 |
| libomp (XGBoost OpenMP) | OK | libomp 23.1.8 |
| Google Chrome | OK | 159.0.8154.112 |
| Arduino CLI | OK | arduino-cli  Version: 1.6.0 Commit: 50a0e80da Date: 2026-11-10T15:30:56Z |
| ESP32 Arduino core | WARN | not installed (planned for the firmware phase) |
| Port 1883 (MQTT broker) | OK | in use by mosquitto (PID 58933) |
| Port 5001 (Backend API) | OK | in use by Python (PID 62704) |
| Port 8000 (Cardio Track) | OK | in use by php (PID 62747) |
| Port 3000 (Heart Guard web) | OK | in use by Python (PID 64315) |

Required tools missing: 0. Warnings: 4.
