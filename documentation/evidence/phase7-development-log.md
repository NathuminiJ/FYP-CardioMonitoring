# Phase 7 Development Log — Wearable simulator and modular firmware source

Date: 19 December 2026  
Status: software simulator verified locally; firmware source added but **not compiled, uploaded or hardware-tested**.

## 1. Scope

Phase 7 added a software-only MQTT wearable simulator and a modular firmware source tree. The simulator sends contract-compatible messages to the local broker; the Phase 6 backend subscriber persists them. It never inserts directly into the database. All evidence in this phase is research-software demonstration evidence, not clinical evidence.

No model was retrained, downloaded or re-extracted. Frozen model identifiers and thresholds were unchanged: `B_single_lead__random_forest__v1` threshold `0.15085023184503468` and `A_multilead__xgboost__v1`. No NHK data, human-connected ECG testing, clinician feedback, patient outcome or device validation is claimed.

## 2. Simulator implementation

Added the Python simulator modules under `wearable/simulator/`:

- `config.py` — validated device identity, broker, scenario, interval, iteration, seed, ECG and buffer settings.
- `payloads.py` — schema-labelled vitals, heartbeat, status and ECG payload builders.
- `scenarios.py` — deterministic scenarios A–E with explicit synthetic/degraded states.
- `buffer.py` — offline buffer that preserves the original `(device_id, boot_id, stream, seq)` identity.
- `publisher.py` — live paho MQTT publishing with QoS 1, retained status and last-will/status lifecycle.
- `cli.py` and `__main__.py` — command-line entry points.
- `config.example.json` and `README.md` — local configuration example and usage/safety notes.

Scenario labels used in this phase:

| Scenario | Purpose |
|---|---|
| A | Stable synthetic telemetry plus real PTB-XL ECG replay (`ecg_id=3`). |
| B | Genuine above-threshold PTB-XL ECG replay (`ecg_id=17`). |
| C | High motion / poor signal quality; no invalid-model inference. |
| D | Sensor disconnection; null values and `missing_reason` preserved. |
| E | Simulated network interruption and duplicate-safe backfill. |

Vitals carry `data_origin: "simulated"`. ECG replay uses public PTB-XL waveforms loaded through `backend.services.ecg.load_ptbxl_replay_window` with `data_origin: "public_dataset"` and `delivery_mode: "replay"`. Synthetic vitals and PTB-XL ECG are **not synchronised measurements from a real patient**. The simulator does not fabricate model scores; inference is performed only by the backend API.

## 3. Live software verification

The simulator was run against a local Mosquitto listener at `127.0.0.1:1883`. Scenario A published status, vitals, heartbeat and one ECG message with paho QoS 1; retained status/LWT behaviour was exercised. Scenario D preserved `spo2=None` and `skin_temperature=None` with reasons `sensor_disconnected` and `sensor_absent`. Scenario E replayed buffered messages with original identities; the backend deduplicated them on `(device_id, boot_id, stream, seq)` and persisted three telemetry rows for `boot_id=205`.

Real PTB-XL ECG payload facts verified in the demo: `ecg_id=3`, `records100/00000/00003_lr`, 1000 samples × 12 leads, `fs=100 Hz`, unit `mV`, primary lead II. The frozen wearable model scored `0.13908850177418533` (below `0.15085023184503468`, class 0). Scenario B used `ecg_id=17`, scoring `0.2746845245952815` (above threshold, class 1). These are model scores on public research ECG records, not diagnoses or clinical outcomes.

Evidence:

- `documentation/evidence/phase7_phase8/demo_transcript.txt` — complete end-to-end transcript.
- `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl` — live Scenario A publish evidence.
- `documentation/evidence/phase7_phase8/demo_latency.json` — measured backend/demo latency components.

## 4. Firmware source status

Added modular firmware source under `wearable/firmware/`: `src/main.cpp`, `wifi_connect`, `mqtt_client`, `sd_buffer`, `heartbeat_status`, `battery_monitor`, `config_compat.hpp`, `pin_map_compat.hpp`, examples and `BUILD_STATUS.md`. `BUILD_STATUS.md` records that PlatformIO and Arduino CLI were absent (`NO_PLATFORMIO`, `NO_ARDUINO_CLI`), and that compile, upload and physical sensor bench tests were **not executed**. No board/port or confirmed hardware was available.

PubSubClient publishing is source-level QoS 0. Raw ADC ECG samples are labelled `RAW_ADC_NOT_INFERENCE_INPUT`; the frozen ECG inference path accepts calibrated mV PTB-XL input, so raw ADC output is not claimed to be model-compatible. No wireless range, battery-life, enclosure/garment or human-ECG test was performed.

## 5. Validation executed

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest tests/wearable/test_phase7.py -q` | **6 passed in 3.40s** |
| Latest combined regression collection of `tests/wearable/test_phase7.py` | 6 passed (295 total passed in the final full run) |
| `ruff check wearable/simulator` | passed |
| `ruff format --check wearable/simulator` | passed |
| Local broker publication and backend persistence | verified in the end-to-end demo |
| Firmware compile/upload/hardware | **not executed; toolchain/hardware absent** |

The focused tests cover config validation, null-versus-zero preservation, real calibrated PTB-XL ECG payload shape, deterministic scenarios, offline-buffer identity and Scenario E backfill identity preservation.

## 6. Safety and limits

- No clinical diagnostic, validation, outcome or recovery claim is made.
- No NHK data, human-connected ECG test, clinician feedback or patient outcome is present.
- No frozen model, threshold or feature-extraction output was changed.
- Firmware remains unverified source only; the software simulator does not verify firmware behaviour.
- Latency numbers are local research-software measurements, not clinical or end-to-end device performance.
