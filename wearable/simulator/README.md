# Wearable simulator (Phase 7)

Software-only research demonstration. It publishes contract-compatible MQTT messages to the local Mosquitto broker; the Flask backend MQTT subscriber persists them. **It never inserts directly into the database.**

## Labels / safety
- Vitals are **synthetic** (`data_origin: "simulated"`). They are not physical sensor measurements.
- ECG replay uses **real PTB-XL waveforms** loaded by `backend.services.ecg.load_ptbxl_replay_window` (`data_origin: "public_dataset"`, `delivery_mode: "replay"`).
- Synthetic vitals and public PTB-XL ECG are **not synchronised measurements from the same real patient**.
- The model classifies PTB-XL MI-associated ECG patterns (research proxy) and is **not** a clinical diagnosis.

## Commands
```bash
PYTHONPATH=. .venv/bin/python -m wearable.simulator list-scenarios

# Scenario A (stable, includes one real PTB-XL replay)
PYTHONPATH=. .venv/bin/python -m wearable.simulator run --scenario A --device cm-sim-000001 --boot-id 1 --interval 2 --iterations 6 --ecg-id 3 --seed 7 --evidence-out /tmp/sim_a.jsonl

# Scenario B (elevated ECG score replay uses ecg_id 17, a genuine above-threshold PTB-XL record)
PYTHONPATH=. .venv/bin/python -m wearable.simulator run --scenario B --device cm-sim-000001 --boot-id 2 --interval 2 --iterations 4 --ecg-id 17 --seed 7

# Scenario D (missing sensors)
PYTHONPATH=. .venv/bin/python -m wearable.simulator run --scenario D --device cm-sim-000001 --boot-id 3 --iterations 3 --once

# Replay buffered messages after interruption
PYTHONPATH=. .venv/bin/python -m wearable.simulator run --scenario A --replay-buffer --buffer-path .tmp/simulator_buffer.jsonl
```

## Scenarios
A stable, B elevated ECG replay (real PTB-XL), C high motion/poor quality, D sensor disconnection, E network interruption+backfill, F low battery, G recovery demo.

## Notes
- Device id must match `^cm-(esp32|sim)-[0-9a-f]{6}$` and be registered/assigned in the backend.
- MQTT broker defaults to local `127.0.0.1:1883`; override with `MQTT_HOST`/`MQTT_PORT`. No credentials in tracked files.
- Buffered messages keep original `(device_id, boot_id, stream, seq)` identities; backend dedupe makes replay safe.
