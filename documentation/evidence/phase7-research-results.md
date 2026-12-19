# Phase 7 Research Results — Wearable simulator

Date: 19 December 2026  
Classification: **software/research demonstration results — not clinical evidence**.

## 1. What was demonstrated

The Python wearable simulator published deterministic, schema-labelled vitals/heartbeat/status and public PTB-XL ECG replay over local MQTT (`127.0.0.1:1883`) to the Phase 6 backend. Scenarios A–E exercised stable telemetry, genuine above-threshold ECG replay, poor signal quality, explicit missing sensor readings and buffered backfill with duplicate-safe identities.

All vitals are synthetic (`data_origin: "simulated"`). ECG is public PTB-XL replay (`data_origin: "public_dataset"`, `delivery_mode: "replay"`). Synthetic vitals and PTB-XL ECG are **not synchronised real-patient data**. No NHK data, human-connected ECG testing, clinician feedback or patient outcome was used.

## 2. Observed software results

| Observation | Result |
|---|---|
| Scenario A publish | 9 QoS 1 messages including one real PTB-XL ECG payload; backend persisted telemetry |
| ECG payload | `ecg_id=3`, `records100/00000/00003_lr`, 1000 × 12, 100 Hz, mV, lead II |
| Frozen wearable inference via backend API | score `0.13908850177418533`, threshold `0.15085023184503468`, class 0 |
| Scenario B ECG | `ecg_id=17`; score `0.2746845245952815`, above threshold, class 1 |
| Scenario C | high motion/poor quality; `ECG_SIGNAL_INSUFFICIENT`; no model inference on invalid ECG |
| Scenario D | `spo2=None`, `skin_temperature=None`, reasons `sensor_disconnected` / `sensor_absent` preserved |
| Scenario E | buffered rows replayed with original identities; backend persisted `boot_id=205 count=3`, deduplicated |
| Local latency | measured in `demo_latency.json`; not clinical or end-to-end device latency |

These numbers show software contract behaviour and frozen-model execution on public research ECG input. They are not diagnostic accuracy, clinical validity, outcome prediction, recovery evidence or device performance.

## 3. Frozen-model and safety statement

No retraining, redownload, feature-extraction rerun or threshold change occurred. `B_single_lead__random_forest__v1` threshold remained `0.15085023184503468`; `A_multilead__xgboost__v1` was unchanged. The simulator did not fabricate model scores; the backend performed inference on the explicit stored-ECG path.

Firmware source added in Phase 7 remains unverified: PlatformIO/Arduino CLI were unavailable (`NO_PLATFORMIO`, `NO_ARDUINO_CLI`), and no compile, upload or hardware test was executed. Raw ADC ECG is labelled `RAW_ADC_NOT_INFERENCE_INPUT` and is not treated as frozen-model input.

## 4. Evidence

- `documentation/evidence/phase7_phase8/demo_transcript.txt`
- `documentation/evidence/phase7_phase8/sim_a_evidence.jsonl`
- `documentation/evidence/phase7_phase8/demo_latency.json`
- `documentation/evidence/phase7-development-log.md`
- `documentation/testing/phase7-testing-report.md`

## 5. Interpretation limits

The research proxy is PTB-XL MI-associated ECG pattern classification, not post-discharge ACS prediction. Local loopback broker/publish success does not establish wireless range, real-sensor fidelity, safety, usability or clinical performance. No combined risk probability, emergency triage, auto-recovery or medical-device claim is supported by these results.
