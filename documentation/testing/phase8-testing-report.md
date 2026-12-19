# Phase 8 Testing Report — Contextual research policy and demo

Date: 2026-12-19  
Scope: contextual policy engine/service/routes, explicit stored-ECG inference, MQTT metadata preservation, alert lifecycle and full regression. Machine-readable evidence is in [`../evidence/phase7_phase8/`](../evidence/phase7_phase8/).

## 1. Commands executed

```bash
.venv/bin/python -m pytest tests/backend/test_phase8.py -q
.venv/bin/python -m pytest tests/backend/test_phase8.py tests/backend/test_phase6.py -q
PYTHONPATH=. .venv/bin/python scripts/demo_phase7_phase8.py   # representative end-to-end command
./scripts/run_tests.sh
```

The full `./scripts/run_tests.sh` log was retained locally; a concise summary is committed as [`../evidence/phase7_phase8/run_tests_summary.txt`](../evidence/phase7_phase8/run_tests_summary.txt).

## 2. Results

| Check | Result |
|---|---|
| Focused `tests/backend/test_phase8.py` | **8 passed** |
| Combined `test_phase8.py + test_phase6.py` | **22 passed in 14.82s** |
| Full `pytest` + coverage | **295 passed in 34.20s**, `TOTAL` branch coverage **59%** |
| Ruff check / format | passed |
| Laravel Pint | passed |
| PHPUnit | **5 passed, 19 assertions** |
| `flutter analyze` | passed |
| Flutter test | **16 passed** |
| Backend `/api/v1/health` | `healthy` |
| Cardio Track / Heart Guard assets | HTTP 200 |
| MQTT loopback | **10/10 messages**, QoS 1, in order |
| End-to-end demo | **PHASE 7 + 8 DEMO PASSED — research software demonstration only; not a clinical decision system.** |
| `./scripts/run_tests.sh` | **all 11 checks passed** on 2026-12-19 |

Focused tests cover policy versioning/validation, unchanged frozen threshold, no merged risk probability, poor-quality/no-inference handling, missing/zero/stale/sensor/battery/symptom findings, API access control, cooldown alert updates and manual resolution.

## 3. Evidence paths

- [`../evidence/phase7_phase8/demo_transcript.txt`](../evidence/phase7_phase8/demo_transcript.txt) — full deterministic demo transcript.
- [`../evidence/phase7_phase8/demo_latency.json`](../evidence/phase7_phase8/demo_latency.json) — measured latency components.
- [`../evidence/phase7_phase8/run_tests_summary.txt`](../evidence/phase7_phase8/run_tests_summary.txt) — full-suite summary.
- [`../evidence/phase8-development-log.md`](../evidence/phase8-development-log.md) and [`../evidence/phase8-research-results.md`](../evidence/phase8-research-results.md).

## 4. Deterministic demo evidence

- Stable PTB-XL `ecg_id=3`: score `0.13908850177418533`, threshold `0.15085023184503468`, class 0.
- Elevated PTB-XL `ecg_id=17`: score `0.2746845245952815`, above threshold, class 1.
- SHAP `status=completed`, `cache_hit=True`; output is model behaviour in uncalibrated positive-class probability space.
- Alert reason `ECG_SCORE_ABOVE_FROZEN_THRESHOLD`, priority `high`, policy `cardiomon-contextual-research@1.0.0`; decision `0.02 ms`, persistence `1.61 ms`. Alert links to prediction/explanation and one audit entry verified.
- API GET `/alerts`, history, patient monitoring and patient explanation returned 200; alert API `1.61 ms`.
- Lifecycle transitions `['created', 'acknowledged', 'resolved_manually']`.
- Poor-quality findings `['ECG_SIGNAL_INSUFFICIENT']` with no model inference on invalid ECG; missing-row findings `['PHYSIOLOGICAL_DATA_MISSING', 'SENSOR_DISCONNECTED']` with null/reason preservation.
- Backfill telemetry `boot_id=205 count=3`; identities deduplicated by the backend.
- Exact latency values are in `demo_latency.json` (preprocessing `17.57 ms`, feature extraction `13.57 ms`, model inference `21.86 ms`, ECG infer API `267.53 ms`, SHAP API `132.13 ms`, contextual review API `6.62 ms`). Frontend delivery latency was not measured.

## 5. Known blockers

- Firmware compile/upload/hardware testing was not executed (`NO_PLATFORMIO`, `NO_ARDUINO_CLI`, no confirmed hardware); simulator results do not verify firmware.
- iOS simulator verification remains outstanding from Phase 1.
- No NHK data, human-connected ECG testing, clinician feedback or patient outcome is present.

## 6. Research limits

This report describes research-software behaviour only. No clinical diagnostic, validation, outcome or recovery claim is made. The system is not described as a medical device or clinically validated. Frozen models and thresholds were unchanged; context was not merged into a risk probability, and recovery was not auto-declared.
