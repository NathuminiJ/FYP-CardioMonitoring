# Phase 7 Testing Report — Wearable simulator

Date: 2026-12-19  
Scope: Python wearable simulator, local MQTT publication, backend persistence and firmware source status. Machine-readable evidence is in [`../evidence/phase7_phase8/`](../evidence/phase7_phase8/).

## 1. Commands executed

```bash
.venv/bin/python -m pytest tests/wearable/test_phase7.py -q
.venv/bin/ruff check wearable/simulator
.venv/bin/ruff format --check wearable/simulator
PYTHONPATH=. .venv/bin/python -m wearable.simulator list-scenarios
PYTHONPATH=. .venv/bin/python scripts/demo_phase7_phase8.py   # representative end-to-end command
./scripts/run_tests.sh
```

Commands for individual scenarios/configuration are documented in `wearable/simulator/README.md`. The end-to-end transcript records the live commands and results actually used for the final demo.

## 2. Results

| Check | Result |
|---|---|
| Focused `tests/wearable/test_phase7.py` | **6 passed in 3.40s** |
| Latest combined regression | 6 Phase 7 tests passed; full `pytest` 295 passed in 34.20s |
| `ruff check wearable/simulator` | passed |
| `ruff format --check wearable/simulator` | passed |
| Local broker listener | verified at `127.0.0.1:1883` |
| Scenario A live publish | 9 QoS 1 messages, 1 ECG publish, 0 buffer remaining |
| Scenario D missing values | `spo2=None`, reasons `sensor_disconnected` / `sensor_absent` preserved |
| Scenario E backfill | 3 telemetry rows for `boot_id=205`, identities deduplicated by backend |
| `./scripts/run_tests.sh` | all 11 checks passed on 2026-12-19 |

Focused test coverage: config/device validation, null-versus-zero preservation, real calibrated PTB-XL ECG payload shape (1000 × 12, 100 Hz, mV, lead II, `ecg_id=3`), deterministic scenarios, offline-buffer identity and Scenario E backfill identity preservation.

## 3. Evidence paths

- [`../evidence/phase7_phase8/demo_transcript.txt`](../evidence/phase7_phase8/demo_transcript.txt) — complete demo transcript.
- [`../evidence/phase7_phase8/sim_a_evidence.jsonl`](../evidence/phase7_phase8/sim_a_evidence.jsonl) — live Scenario A publish records.
- [`../evidence/phase7_phase8/demo_latency.json`](../evidence/phase7_phase8/demo_latency.json) — measured latency components.
- [`../evidence/phase7_phase8/run_tests_summary.txt`](../evidence/phase7_phase8/run_tests_summary.txt) — full-suite summary.
- [`../evidence/phase7-development-log.md`](../evidence/phase7-development-log.md) and [`../evidence/phase7-research-results.md`](../evidence/phase7-research-results.md).

## 4. Demo observations

The demo used synthetic vitals and public PTB-XL ECG replay; these are not synchronised real-patient data. Scenario A loaded `records100/00000/00003_lr` (1000 samples, 100 Hz, mV, lead II) and the backend produced a frozen-model score `0.13908850177418533` below the unchanged threshold `0.15085023184503468` (class 0). Scenario B used `ecg_id=17`, scoring `0.2746845245952815` above the threshold (class 1). Scenario C produced `ECG_SIGNAL_INSUFFICIENT` with no inference on the invalid ECG. No NHK data, human-connected ECG test, clinician feedback or patient outcome was involved.

## 5. Known blockers

- **Firmware:** compile/upload/hardware tests not executed. PlatformIO/Arduino CLI unavailable (`NO_PLATFORMIO`, `NO_ARDUINO_CLI`); no confirmed board/port or hardware. `wearable/firmware/BUILD_STATUS.md` records this. Raw ADC ECG is labelled `RAW_ADC_NOT_INFERENCE_INPUT`.
- **iOS simulator:** verification remains outstanding from Phase 1 in this workspace.
- Latency figures are local software measurements; they do not establish device, wireless, clinical or end-to-end performance.

## 6. Research limits

No result here is clinical validation, diagnostic evidence, an outcome claim or a medical-device claim. Models and thresholds were unchanged. MQTT QoS/live-publish success is loopback research-software evidence only.
