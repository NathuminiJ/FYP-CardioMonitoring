# Phase 8 Research Results — Contextual research policy

Date: 19 December 2026  
Classification: **software/research demonstration results — not clinical evidence**.

## 1. What was demonstrated

Phase 8 evaluated a versioned research policy (`cardiomon-contextual-research@1.0.0`) over existing frozen ECG model results and labelled synthetic telemetry context. The pure engine emitted separate findings; the persistence service stored them and created/updated an active alert within the configured cooldown. An authorised clinician acknowledged and manually resolved the alert. Contextual review/history and patient-friendly views were retrieved through the API.

This is an experimental monitoring workflow only. It is not a diagnosis, emergency triage decision, outcome predictor, recovery detector, clinically validated system or medical device.

## 2. Observed software results

| Observation | Result |
|---|---|
| Stable PTB-XL `ecg_id=3` | score `0.13908850177418533`, unchanged threshold `0.15085023184503468`, class 0 |
| Elevated PTB-XL `ecg_id=17` | score `0.2746845245952815`, above threshold, class 1 |
| Explanation | SHAP `status=completed`, `cache_hit=True` in the final demo; uncalibrated positive-class probability space |
| Contextual alert | `ECG_SCORE_ABOVE_FROZEN_THRESHOLD`, `high`, policy `cardiomon-contextual-research@1.0.0`, decision `0.02 ms`, persistence `1.61 ms` |
| Alert lifecycle | `['created', 'acknowledged', 'resolved_manually']` with audit links |
| Poor quality | `['ECG_SIGNAL_INSUFFICIENT']`; no inference on invalid ECG |
| Missing physiology | `['PHYSIOLOGICAL_DATA_MISSING', 'SENSOR_DISCONNECTED']`; null and reasons preserved |
| Backfill | `boot_id=205`, `count=3`; identities deduplicated by the backend |
| Local latency | `demo_latency.json` records ECG infer API `267.53 ms`, SHAP API `132.13 ms`, review API `6.62 ms`, alert API `1.61 ms` |

No combined unvalidated risk probability was produced. A poor-quality ECG produced an insufficiency finding instead of a fabricated score. Missing physiology remained a separate finding. The above-threshold event was not suppressed by activity; a falling score did not mark recovery; resolution required explicit manual action.

## 3. Frozen-model and data statement

No model was retrained, redownloaded or re-extracted. Frozen identifiers/thresholds were unchanged: `B_single_lead__random_forest__v1` threshold `0.15085023184503468` and `A_multilead__xgboost__v1`. Inference occurred only through the explicit stored-ECG API route; MQTT callbacks/worker did not perform inference and metadata was preserved through ingestion.

Data is synthetic vitals plus public PTB-XL ECG replay, **not synchronised real-patient data**. No NHK data, human-connected ECG test, clinician feedback or patient outcome was used.

## 4. Evidence

- `documentation/evidence/phase7_phase8/demo_transcript.txt`
- `documentation/evidence/phase7_phase8/demo_latency.json`
- `documentation/evidence/phase8-development-log.md`
- `documentation/testing/phase8-testing-report.md`

## 5. Interpretation limits

Findings are transparent rule outcomes from technical demonstration thresholds, not clinical reference ranges or validated alarm performance. Latencies are local backend/demo measurements after the ECG window was available; frontend delivery latency was not measured. Firmware compile/hardware testing and iOS simulator verification remain outstanding. These results support research-software demonstration only.
