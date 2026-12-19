# Phase 13 demonstration screenshots

Genuine screenshots of the running applications, captured on 19 Dec 2026 (approx. 22:45–23:10 +0530) with
`scripts/capture_screenshots.py`. That script drives the real UIs through headless Google Chrome (Playwright)
against the live local stack:

- Flask API on :5001
- Laravel Cardio Track on :8000
- Flutter Web Heart Guard release build on :3000
- Mosquitto on :1883

Nothing was mocked or edited. All patients are fictional demonstration records. Telemetry is from the wearable
simulator, and ECGs are public PTB-XL replays (ECG 3 and ECG 17). No physical sensor data appears in any image.

Capture notes:

- For element captures, the script switches the sticky page header to `position: static` so that it does not
  cover the captured section. This is a presentation-only change.
- Full-page captures (`12-alert-history`, `14-research-analytics`) render the fixed sidebar only for the
  first viewport height. This is an artefact of full-page capture.

| Cardio Track (1440×900 @1.5x) | Scenario state |
|---|---|
| `cardio-track/01-login.png` | Clinician login |
| `cardio-track/02-overview.png` | Overview, stable baseline |
| `cardio-track/03-patient-management.png` | Patient list, search and filter |
| `cardio-track/04-patient-monitoring.png` | Patient monitoring (live tiles, ECG, history) |
| `cardio-track/05-ecg-waveform.png` | Stored PTB-XL ECG 3 replay, lead II, 100 Hz |
| `cardio-track/06-physiological-charts.png` | Historical HR, SpO2 and temperature |
| `cardio-track/07-classification-below-threshold.png` | ECG 3: calibrated score 0.1391 < frozen threshold 0.1509 |
| `cardio-track/08-classification-above-threshold.png` | ECG 17: calibrated score 0.2747 ≥ frozen threshold 0.1509 |
| `cardio-track/09-shap-explanation.png` | TreeSHAP contributions in the uncalibrated output space (base 0.3377 → output 0.4332) |
| `cardio-track/10-lime-comparison.png` | SHAP plus LIME local surrogate, with LIME's discretised feature conditions |
| `cardio-track/11-automatic-alert.png` | Automatic `ECG_SCORE_ABOVE_FROZEN_THRESHOLD` alert with context and model evidence |
| `cardio-track/12-alert-history.png` | Same alert after acknowledgement and manual resolution with notes (audit history) |
| `cardio-track/13-device-management.png` | Devices, connectivity, battery, sensors and data origin |
| `cardio-track/14-research-analytics.png` | Phase 4 and Phase 5 research results from generated artifacts |
| `cardio-track/15-explainability-list.png` | Latest classification per patient |

| Heart Guard (390×844 @2x, mobile) | Content |
|---|---|
| `heart-guard/01-login.png` | Patient login with research disclaimer |
| `heart-guard/02-home.png` | Greeting, wearable status, alerts summary, latest readings |
| `heart-guard/03-physiological-readings.png` | Latest readings and the patient-friendly research ECG check |
| `heart-guard/04-health-trends.png` | Heart rate, SpO2 and temperature trends |
| `heart-guard/05-weight-history.png` | Weight trend |
| `heart-guard/06-notifications.png` | Backend notifications with read/unread state |
| `heart-guard/07-symptom-reporting.png` | Symptom selection, severity, notes, history |
| `heart-guard/08-weight-recording.png` | Weight entry and weight history |
| `heart-guard/09-profile.png` | Patient profile and wearable summary |
| `heart-guard/10-wearable-status.png` | Device connectivity, battery, sensor availability, disclaimer |

Heart Guard shows "Wearable not connected" because the simulator had been stopped and the last heartbeat was older
than the connectivity window. The latest stored readings remain visible with their measurement time.

To reproduce:

```bash
python3.11 -m venv tmp/shotvenv && tmp/shotvenv/bin/pip install playwright==1.49.1
./scripts/demo_control.sh reset && ./scripts/demo_control.sh stable
tmp/shotvenv/bin/python scripts/capture_screenshots.py clinician-stable
./scripts/demo_control.sh elevated
tmp/shotvenv/bin/python scripts/capture_screenshots.py clinician-elevated
tmp/shotvenv/bin/python scripts/capture_screenshots.py clinician-lime
tmp/shotvenv/bin/python scripts/capture_screenshots.py patient
```

The `clinician-lime` stage re-captures 08–10 once the LIME result exists.
