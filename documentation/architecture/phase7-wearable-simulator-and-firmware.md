# Phase 7 — Wearable simulator and firmware source

| Item | Value |
|---|---|
| Document status | v1.0, 19 December 2026 (Phase 7 software demo + firmware source preparation) |
| Scope | Python wearable simulator that publishes real MQTT C4/C6-style payloads, and modular ESP32 firmware source for bench/assembly preparation |
| Research position | Research/demonstration prototype only. Not a medical device. Not for diagnosis, emergency detection, or treatment decisions. |

## 1. Purpose

Phase 7 provides a reproducible software wearable path and a firmware source baseline so the backend can be exercised with contract-compatible device traffic without claiming physical hardware validation.

- **Simulator (implemented and exercised):** `wearable/simulator/` publishes MQTT messages to the local Mosquitto broker; the dedicated backend subscriber (`python -m backend.mqtt_ingest`) validates, deduplicates, and persists them. The simulator never writes to the database directly.
- **Firmware (source only):** `wearable/firmware/` contains modular ESP32 source, proposed pin-map/config templates, and build-status evidence. Physical compile/upload/hardware verification was not executed in this workspace.

Related: [phase6-backend-integration.md](phase6-backend-integration.md), [mqtt-topic-conventions.md](mqtt-topic-conventions.md), [api-data-contracts.md](api-data-contracts.md), [technical-decision-records.md](technical-decision-records.md), [../testing/](../testing/).

## 2. Component boundary

```text
Python simulator (wearable.simulator)          ESP32 firmware source (wearable/firmware)
  - paho-mqtt client                              - PubSubClient MQTT client
  - publishes to 127.0.0.1:1883 (default)           - publishes to configured broker
  - QoS 1 publishes (paho wait_for_publish)         - QoS 0 publishes (PubSubClient)
  - synthetic vitals + real PTB-XL ECG replay       - physical sensor acquisition (not bench-verified)
  - local JSONL buffer for interruption replay      - SD buffer for offline replay (code present, not hardware-verified)
                    \                                 /
                     \                               /
                      -> Mosquitto broker (local) <- 
                                      |
                                      v
                     backend/mqtt_ingest.py (dedicated subscriber)
                       - validates topic/payload identity
                       - bounded queue + single DB worker
                       - idempotent DB writes; NO AI inference in callbacks/worker
                                      |
                                      v
                           SQLite / Flask API (explicit actions)
```

## 3. Python wearable simulator (implemented)

### 3.1 Entry point and configuration

- Entry point: `python -m wearable.simulator` (`wearable/simulator/cli.py`).
- Config: CLI flags and optional JSON config (`config.example.json`), with env overrides `MQTT_HOST` / `MQTT_PORT` (`wearable/simulator/config.py`). No credentials are stored in tracked files.
- Default broker: `127.0.0.1:1883`. Default device: `cm-sim-000001`. Boot/sequence identity is explicit (`--boot-id`, per-stream `seq` counters).

### 3.2 Scenario contract

Scenarios are defined in `wearable/simulator/scenarios.py`:

| Scenario | Purpose | Key behaviour |
|---|---|---|
| A | Stable monitoring | Synthetic vitals (`data_origin=simulated`), good quality, one real PTB-XL ECG replay. |
| B | Elevated ECG score demo | Stable synthetic vitals plus real PTB-XL ECG replay selected by `--ecg-id` (demo uses 17). |
| C | High motion / poor quality | High movement, `signal_quality=poor`; no ECG inference from invalid input. |
| D | Sensor disconnection | Missing SpO₂/temperature with `null` values and explicit `missing_reasons`; sensor availability false. |
| E | Network interruption | Buffers vitals during simulated interruption, reconnects, replays/backfills with preserved identities. |
| F | Low battery | Declining simulated battery; maintenance context only (no cardiovascular interpretation). |
| G | Recovery demonstration | Degraded/missing-sensor context then returns to stable synthetic vitals; no clinical recovery claim. |

Scenario E demonstrates backfill/replay identity preservation: buffered messages keep original `(device_id, boot_id, stream, seq)`. Vitals replay is published to `.../backfill/vitals` with `delivery_mode=backfill` (see `publisher.replay_buffer()`).

### 3.3 Data provenance and ECG replay

- Vitals are **synthetic** (`data_origin: "simulated"`). They are not physical sensor measurements.
- ECG replay loads **real PTB-XL** windows via `backend.services.ecg.load_ptbxl_replay_window(ecg_id)` (`publisher.py`). The demo uses public PTB-XL `ecg_id=3` for the stable/below-threshold case and `ecg_id=17` for the elevated above-threshold case. The PTB-XL window is 10 s, 12-lead, 1000 samples, 100 Hz, calibrated mV, primary lead II (as produced by the Phase 3 replay loader).
- **Not synchronised:** synthetic vitals and public PTB-XL ECG are not synchronised measurements from the same real patient. UIs/reports must keep this provenance visible (TDR-014).

### 3.4 MQTT publishing behaviour

`wearable/simulator/publisher.py`:

- Uses `paho.mqtt.client` with callback API v2.
- Sets an MQTT Last Will as retained offline status (`.../status`, QoS 1, `reason=last_will`) before connecting.
- Publishes status/heartbeat/vitals/ecg with QoS 1 (`qos=1` passed to publish; paho `wait_for_publish` used). Status is retained.
- Records publish evidence as JSONL when `--evidence-out` is set (topic, seq, boot_id, published_at_ms, mode, ok). Evidence files are overwritten per run.
- Offline buffer (`OfflineBuffer`, JSONL) preserves full payload identity; records are removed only after successful replay publish. Backend dedupe on `(device_id, boot_id, stream, seq)` is the persistence safety net.

### 3.5 Simulator limitations

- Software-only; no radio, antenna, power, enclosure, electrode, or real-sensor behaviour is exercised.
- It does not perform AI inference and does not fake model scores.
- Broker default is local/unauthenticated for development; production-like TLS/ACL deployment is a separate hardening step (see MQTT conventions/TDR-004).

## 4. ESP32 firmware source (present, not hardware-verified)

### 4.1 Source layout

`wearable/firmware/` is modular:

- `src/main.cpp` — orchestration/scheduler.
- Modules: `ecg_acquisition`, `max30102_acquisition`, `temperature_acquisition`, `activity_acquisition`, `signal_quality`, `battery_monitor`, `wifi_connect`, `mqtt_client`, `sd_buffer`, `heartbeat_status`, `error_handler`, `serial_debug`.
- `include/cardiomon_config.h.example` and `include/cardiomon_pin_map.h.example` are templates; real `cardiomon_config.h` / `cardiomon_pin_map.h` are local-only (gitignored). Example defaults show device id `cm-esp32-000001`, MQTT port 1883, ECG 100 Hz / 10 s window.

### 4.2 Firmware MQTT behaviour

`src/mqtt_client.cpp` uses **PubSubClient**:

- Connects with MQTT Last Will on `cardiomon/v1/devices/<device_id>/status` (retained, QoS 0 as published by PubSubClient; payload includes offline reason `last_will`).
- Publishes status as retained (`publish(..., true)`), heartbeat/vitals/ecg as non-retained.
- Publishes are **QoS 0** at the client library level (PubSubClient does not expose QoS 1 publish in this code path). This is an explicit firmware limitation; the Python simulator uses QoS 1.
- Payloads include `device_id`, `boot_id`, `seq`, `schema`, timestamps/uptime, and `firmware_version`. ECG payload carries `unit: "adc_counts"`, `units.adc: "raw_adc"`, leads `["II"]`, lead-off and quality metadata.

### 4.3 Raw ADC ECG boundary (safety-critical)

The firmware ECG path is raw ADC-count acquisition. Its payload is labelled `RAW_ADC_NOT_INFERENCE_INPUT` by design:

- Firmware ECG is **not** calibrated mV and is **not** PTB-XL-equivalent.
- The frozen inference pipeline requires calibrated mV input and the expected schema/lead contract (`backend/services/ecg.py` rejects unsupported units / non-mV for raw inference and enforces lead/range checks).
- Raw ADC-count ECG from firmware is therefore **not accepted by the ML inference path** and must not be presented as a model-ready clinical signal.
- The genuine inference path demonstrated in Phase 7/8 is: real PTB-XL calibrated mV replay -> persisted as ECG recording by MQTT subscriber -> explicit `POST /api/v1/ecg/<recording_id>/infer` -> frozen Phase 3 feature extraction + frozen Phase 4 model. Inference remains outside the MQTT subscriber/callback/worker.

### 4.4 Build/verification status (not executed)

Source: `wearable/firmware/BUILD_STATUS.md` (recorded 2026-12-19).

| Check | Result |
|---|---|
| `pio` / `platformio` available | NOT AVAILABLE (`NO_PLATFORMIO`) |
| `arduino-cli` available | NOT AVAILABLE (`NO_ARDUINO_CLI`) |
| `pio run -e esp32dev` compile | NOT EXECUTED (toolchain absent) |
| `pio run -e esp32dev -t upload` | NOT EXECUTED (no confirmed board/port) |
| Physical sensor bench tests | PENDING (no hardware in workspace) |
| Human-connected ECG test | NOT PERMITTED (requires isolation review, ethics approval, supervision, safety procedure) |

**Honest status:** firmware source is present and modular; it is **not** claimed to be compiled, uploaded, bench-verified, or deployed on real hardware. The simulator/backend software demo does not verify firmware.

### 4.5 Firmware limitations and next hardware steps

- Exact ESP32 board variant, pin map, electrode placement, and sensor wiring are **proposed/unverified**.
- No AD8232/MAX30102/DS18B20/MPU6050/SD/battery electrical verification was performed.
- No wireless range, battery life, motion-artifact, lead-off, or clinical-signal quality evidence exists from this workspace.
- Before any human-contact ECG test: electrical isolation review, ethics approval, supervised bench procedure, and documented safety controls are required.
- Before firmware ECG can be used for model inference: bench calibration to mV, lead/placement validation, signal-quality evidence, and an explicit calibration/provenance contract update are required.

## 5. Evidence (software demo)

The end-to-end Phase 7/8 demo script (`scripts/demo_phase7_phase8.py`) ran against local Mosquitto and a local demo SQLite DB. It captured latency evidence at `results/metrics/phase7_phase8/demo_latency.json`:

- Stable ECG replay: `ecg_id=3`, score `0.13908850177418533`, threshold `0.15085023184503468`, predicted class `0` (below threshold).
- Elevated ECG replay: `ecg_id=17`, score `0.2746845245952815`, predicted class `1` (above threshold).
- SHAP completed with `cache_hit=True` in demo.
- Alert lifecycle transitions observed: `['created', 'acknowledged', 'resolved_manually']`.
- Latency (ms, n=1 demo measurements): preprocessing 17.57, feature extraction 13.57, model inference 21.86, ECG infer API 267.53, contextual decision 0.02, contextual persistence 1.61, SHAP API 132.13, contextual review API 6.62, alert API 1.61. `broker_to_persistence_ms` is a coarse demo measurement (0.0 ms recorded in this run).

Focused tests already verified (reported by implementation): 6 Phase 7 tests passed, 8 Phase 8 tests passed, 22 combined Phase 8 + Phase 6 passed. Full regression was still being rerun at the time of this document; do not treat this as a final coverage claim.
