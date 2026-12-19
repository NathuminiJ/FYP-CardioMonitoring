# Phase 6 Research Results — Demonstrated backend workflow

Date: 2026-12-19
Status: research/demo evidence. These outputs are **not** clinical results.

## 1. What was actually demonstrated

A deterministic local workflow connected the frozen Phase 4 research models and Phase 5 explanation engine to the Flask API, end to end:

1. a synthetic SQLite database was seeded (3 patients, 3 registered devices, active assignments, one labelled demonstration alert);
2. a labelled synthetic C4 vitals message was published twice over MQTT QoS 1 and persisted **once**, with `spo2: null` preserved as missing and heart rate `0.0` preserved as a real reading in the automated test;
3. a real 10 s / 100 Hz PTB-XL lead-II record in millivolts was replayed through the genuine Phase 3 preprocessing and feature pipeline;
4. the frozen wearable model produced an experimental score and a genuine SHAP explanation;
5. clinician and patient role checks, dashboard totals and database relationships were verified.

Full transcript: [`phase6/phase6_demo.txt`](phase6/phase6_demo.txt).

## 2. Frozen inference output (public-dataset replay)

| Field | Value |
|---|---|
| Record | `records100/00000/00003_lr` (`ecg_id=3`) |
| Window | 1000 samples, 100 Hz, 10.0 s, mV, lead II in PTB-XL lead order |
| Pathway / model | `B_single_lead` / `B_single_lead__random_forest__v1` |
| Status | `completed` |
| Experimental score | `0.13908850177418533` |
| Frozen threshold | `0.15085023184503468` |
| Predicted class | `0` |
| Measured preprocessing | 20.36 ms |
| Measured feature extraction | 13.09 ms |
| Measured model inference | 82.98 ms |
| Measured API response | 384.83 ms (excludes the 10 s acquisition window) |

The automated test also replays `ecg_id=1` and asserts the exact frozen score `0.0625157356363584`, class `0`, and that all three latency components are measured. Both scores are reproducible from the frozen artefact and the frozen schema; no threshold or model parameter was changed.

## 3. Explanation output

- Genuine SHAP explanation from `ml_engine/explainability/service.py`, `cache_hit=False`, `shap_api_ms=696.03`, `status=completed`.
- Output space reported as `positive_class_probability_uncalibrated`.
- LIME is available as a secondary method and is exercised by the focused test suite; its local surrogate fidelity remains poor/moderate as recorded in the Phase 5 results.
- A second patient cannot read another patient's explanation even when the payload is served from cache.

## 4. Telemetry output

- Identity `(cm-sim-000001, 101, vitals, 9001)` persisted once from two QoS 1 publications; `broker_to_persist_ms=1.0`.
- `spo2=None` with `missing_reason=warming_up` is stored as missing, not fabricated as zero; an actual `0.0` heart rate is stored as a real measurement (test).
- Unregistered devices are rejected; unassigned devices return `DEVICE_UNASSIGNED`; patients cannot use the HTTP mirror.
- `broker_to_persist_ms` is a local loop-back measurement between publish and persistence, **not** a wearable-to-cloud or clinical alert latency.

## 5. Interpretation and limits

These numbers demonstrate that the *software pipeline* works with real research data and frozen models. They do **not** establish:

- any ability to predict post-discharge ACS deterioration (PTB-XL MI labelling is a research proxy, L-01/L-33);
- diagnostic accuracy of a physical wearable (no calibrated device data was used; L-38/L-41);
- clinical validity of SHAP/LIME outputs (they explain an uncalibrated estimator, L-42);
- end-to-end alert latency or false-positive performance (early-warning rules are not implemented);
- results on National Hospital Kandy data (none assumed or simulated; DR-04).

Synthetic telemetry, PTB-XL replay and hypothetical physical wearable readings are separately labelled via `data_origin`/`delivery_mode` and must never be presented interchangeably. The demonstration database contains only synthetic profiles and is gitignored.

## 6. Reproduction

```bash
# broker must be listening on 127.0.0.1:1883
PYTHONPATH=. CARDIOMON_DEMO_PASSWORD='<local value>' .venv/bin/python scripts/demo_phase6.py
```

No secret is printed or stored in tracked files. The demo refuses to seed in a `production` configuration. Full test/coverage numbers and commands are in [`../testing/phase6-testing-report.md`](../testing/phase6-testing-report.md).
