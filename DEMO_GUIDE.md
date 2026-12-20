# Demonstration guide (20 December 2026)

Research prototype. Scores are **experimental PTB-XL MI-pattern classification scores**, not diagnoses and not
probabilities of future ACS deterioration. Telemetry comes from the **wearable simulator**; ECG comes from **real
PTB-XL recordings replayed** through the backend. No physical sensor data, firmware run or clinical validation is
involved.

## 1. Start

```bash
cd FYP-CardioMonitoring
source .venv/bin/activate
./scripts/demo_control.sh start     # Mosquitto, Flask API, MQTT subscriber, Cardio Track, Heart Guard web
./scripts/demo_control.sh status
./scripts/demo_control.sh reset     # fresh fictional demo data (use "seed" to keep existing data)
./scripts/demo_control.sh stable    # baseline telemetry + ECG 3 classification
```

If Heart Guard was changed, rebuild first: `cd heart_guard && flutter build web --release --no-web-resources-cdn`.

| Application | URL | Account |
|---|---|---|
| Cardio Track (clinician) | http://localhost:8000 | `clinician@cardiomonitoring.local` |
| Heart Guard (patient) | http://localhost:3000 | `patient@cardiomonitoring.local` (linked to Saman Silva, CMP-2026-0001) |
| Flask API | http://127.0.0.1:5001/api/v1/health | — |

The password is the value of `CARDIOMON_DEMO_PASSWORD` in the local `.env` (not committed). After `reset`, sign in
again in both applications because earlier sessions refer to deleted data.

## 2. Scenario order

Run each command in a terminal. Both applications poll the API every few seconds.

| Step | Command / action | Expected (verified 19 Dec 2026; UI wording re-verified after the Phase 14 redesign, 20 Dec 2026) |
|---|---|---|
| 1 | `stable` | Vitals appear in both apps; ECG 3 score **0.1391** < threshold **0.1509** → below threshold; SHAP completed. A medium `SYMPTOM_REQUIRES_REVIEW` alert also appears, triggered by the seeded synthetic fatigue report |
| 2 | `elevated` | ECG 17 score **0.2747** → above threshold; high-priority `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` alert. Cardio Track overview: Saman Silva moves to the top of the review queue with the reasons listed |
| 3 | Cardio Track → Patients → Saman Silva | Status strip (backend API · wearable connection · signal · freshness), live vitals, real ECG waveform (Lead II mV), plain-language experimental classification with top factors. Expand *Score, threshold and model details*, *SHAP explanation* and *LIME comparison* for research detail |
| 4 | Cardio Track → Alerts → open alert | Contextual reason, policy `cardiomon-contextual-research@1.0.0`, prediction and SHAP IDs |
| 5 | Acknowledge, then Resolve with notes | Audit history shows Created → Acknowledged → Resolved manually |
| 6 | Heart Guard → Home shortcuts *Report a symptom* / *Record my weight* (or the Report tab) | Separate forms; the confirmation says the information may not have been reviewed yet; the clinician sees it on the patient page. The patient app shows no scores, thresholds or model names; the Updates tab shows plain-language messages and the Me tab shows the wearable and research information |
| 7 | `poor-signal` | `ECG_SIGNAL_INSUFFICIENT` (no inference on poor-quality ECG); Heart Guard shows reduced-signal guidance |
| 8 | `disconnect` | `DEVICE_CONNECTIVITY_INTERRUPTION`; Heart Guard shows "Wearable not connected" with last-known values and time |
| 9 | `restore` | Stable telemetry resumes; device active |

Phase 14 note: Cardio Track shows API connectivity, wearable connectivity, signal quality and reading freshness as
separate indicators. In Heart Guard, the bottom navigation is Home · Trends · Updates · Report · Me.

Patient isolation: the patient token can only read its own patient record. Other patients, `/devices` and
other patients' symptoms, weights and telemetry return 403; requests without a token return 401.

## 3. Stop

```bash
./scripts/demo_control.sh stop
```

## 4. Troubleshooting

- `./scripts/demo_control.sh status` shows each service; restart one with `./scripts/stop_all.sh <name>` then
  `./scripts/start_<name>.sh --background`.
- Cardio Track redirects to login when the backend token expires. Heart Guard holds the token in memory only (by
  design, nothing is written to browser storage), so a browser refresh requires signing in again. Use in-app
  navigation instead of refreshing during the demonstration.
- Full regression: `./scripts/run_tests.sh` (may change demo data; run `reset` and `stable` afterwards).

## 5. Secure backup (run after the demonstration, with services stopped or running)

```bash
./scripts/backup_project.sh /Volumes/<BackupDrive> --dry-run   # shows file count and size (~1.4 GB)
./scripts/backup_project.sh /Volumes/<BackupDrive>             # prompts for an image passphrase
```

This creates `FYP-CardioMonitoring-backup-<timestamp>.dmg` (AES-256 encrypted) and a `.sha256` file on the external
drive. The image contains the source code, local `.env` files, PTB-XL datasets, `results/` (model binaries, frozen
manifests, SHAP/LIME artifacts, metrics and figures), SQLite databases (copied with `sqlite3 .backup`), screenshots,
documentation, scripts and a `git bundle` holding the full history. It leaves out `.venv`, `vendor`,
`node_modules`, Flutter `build`/`.dart_tool`, the firmware toolchain/`.pio` and `tmp/`. Recreate these with
`requirements-lock.txt`, `composer install`, `npm ci` and `flutter pub get`. Nothing is uploaded. Store the passphrase
separately, and do not copy the image, `.env` or datasets to GitHub or any shared drive.

Restore: `hdiutil attach FYP-CardioMonitoring-backup-<timestamp>.dmg`. Then copy the folder, or run
`git clone FYP-CardioMonitoring-history.gitbundle`.

## 6. Limitations to state during the demonstration

- Models classify PTB-XL MI-associated ECG patterns; they do not predict future cardiac events and are not
  clinically validated. A below-threshold result is not evidence of safety.
- SHAP attributes the uncalibrated model output; the displayed classification score is calibrated. LIME fidelity is
  limited (directional only).
- Physiological telemetry is simulated. Readings the simulator does not provide are stored as `null` and shown as
  "Unavailable" (never as 0 or an invented normal value).
- ESP32 firmware compiles with PlatformIO for `esp32dev` (`wearable/firmware/BUILD_STATUS.md`) but has not been
  flashed or tested on hardware; no human-connected testing.
- Native iOS build was not verified; Flutter Web is the demonstration target.
