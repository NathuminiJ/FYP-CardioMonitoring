# Phase 6 Testing Report — Backend integration

Date: 2026-12-19
Scope: Flask/SQLite backend vertical slice (auth, patients, devices, telemetry, MQTT ingestion, inference, explanations, clinical workflows, health). Raw machine-readable excerpts are in [`../evidence/phase6/`](../evidence/phase6/).

## 1. Automated tests added

- `tests/backend/test_phase6.py` — **14 focused tests**, all passing:
  1. `test_auth_invalid_credentials_and_validation` — wrong credentials 401, empty login 422, PBKDF2 hash never the plain password.
  2. `test_token_refresh_and_revocation` — refresh rotates the token, old refresh 401, logout revokes access.
  3. `test_role_permissions_and_patient_isolation` — patient reads own summary but not another patient's; patient cannot list devices or create patients.
  4. `test_device_registration_and_assignment` — duplicate device 409; successful active assignment.
  5. `test_telemetry_validation_missing_values_and_dedupe` — all-critical-missing 422; `0.0` retained as a real heart rate; `spo2: null` retained with `missing_reason`; duplicate insert produces one row.
  6. `test_telemetry_rejects_unassigned_device_and_patient_http_mirror` — unassigned device `403 DEVICE_UNASSIGNED`; patient blocked from HTTP mirror `403 FORBIDDEN`.
  7. `test_manifest_checksum_and_explicit_model_registry` — manifest sidecar SHA-256 matches; schema checksums match; mismatched pathway/model rejected.
  8. `test_exact_feature_schema_validation_and_wrong_pathway` — wrong pathway `422 WRONG_PATHWAY`; wrong schema version / missing feature `422 FEATURE_SCHEMA_MISMATCH`; good request uses pinned model and frozen threshold `0.15085023184503468`.
  9. `test_raw_ptbxl_replay_inference_persistence_and_explanations` — real PTB-XL record scored `0.0625157356363584`, class 0, all three latency components measured; SHAP and LIME complete; patient access allowed, cross-patient cache access 403.
  10. `test_explanation_failure_is_explicit` — forced engine error yields status `failed` with `failure_reason`.
  11. `test_clinical_workflows_and_dashboard` — alert acknowledgement, symptom/weight recording, dashboard totals.
  12. `test_fresh_sqlite_schema_constraints` — fresh DB builds ≥14 tables, `PRAGMA foreign_key_check` clean, invalid FK insert raises `IntegrityError`.
  13. `test_database_relationships_and_audit_persistence` — device→assignment→patient links, audit and revoked-token persistence.
  14. `test_mqtt_ingestion_via_broker` — publishes one vitals message twice through the local broker; the dedicated subscriber persists exactly one row (skips if no broker).

## 2. Commands executed

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest tests/backend/test_phase6.py -q --disable-warnings
./scripts/run_tests.sh
PYTHONPATH=. CARDIOMON_DEMO_PASSWORD='<local value>' .venv/bin/python scripts/demo_phase6.py
curl -fsS http://127.0.0.1:5001/api/v1/health
```

The full log of `./scripts/run_tests.sh` is retained locally in `logs/tests/` (gitignored); a key-output excerpt is committed as `../evidence/phase6/run_tests_summary.txt`.

## 3. Actual results

| Check | Result |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | All 180 files already formatted |
| Focused `tests/backend/test_phase6.py` | **14 passed in 13.64s** |
| Full `pytest` + coverage | **280 passed in 31.45s** |
| Coverage (`backend` + `ml_engine`) | `TOTAL 8160 stmts, 3227 miss, 1834 branches, 220 partial, 58%` |
| Laravel Pint | passed |
| PHPUnit | **5 passed, 19 assertions** (135 ms) |
| `flutter analyze` | No issues found (3.5s) |
| Flutter test | **15 passed** (`00:00 +15: All tests passed!`) |
| Live backend health probe | `healthy`, 3 checks up, frozen model check `manifest_sha256_and_artifacts` |
| Cardio Track / Heart Guard web asset probes | 200 |
| MQTT loopback publish-subscribe | **10/10 messages**, in order, 0.093/0.122/0.166 ms min/median/max |
| `demo_phase6.py` | **PHASE 6 DEMO PASSED** |

All checks in the final `./scripts/run_tests.sh` run passed (`[ OK ] All executed checks passed.`).

## 4. Deterministic demo evidence

Executed with a locally supplied `CARDIOMON_DEMO_PASSWORD` (never printed). Full transcript: [`../evidence/phase6/phase6_demo.txt`](../evidence/phase6/phase6_demo.txt).

- Broker listener verified; demo SQLite seeded; dedicated subscriber launched as a separate process.
- Labelled synthetic telemetry published twice (QoS 1); **one** persisted row, `heart_rate=74.0`, `spo2=None`, `broker_to_persist_ms=1.0` (loopback only).
- Real PTB-XL `records100/00000/00003_lr`, 1000 samples, 100 Hz, mV, 10 s.
- Frozen `B_single_lead__random_forest__v1`: `status=completed`, `score=0.13908850177418533`, `threshold=0.15085023184503468`, `class=0`.
- Measured `preprocessing_ms=20.36`, `feature_extraction_ms=13.09`, `model_inference_ms=82.98`, `api_response_ms=384.83`; the 10 s acquisition window is not included in API response time.
- Genuine SHAP explanation `status=completed`, `cache_hit=False`, `shap_api_ms=696.03`, `output_space=positive_class_probability_uncalibrated`.
- Dashboard totals: 3 patients, 3 active devices, 1 open alert, 1 prediction, 0 pending explanations.
- Patient sees own prediction/explanation/telemetry (200) but another patient's summary is 403.
- Persisted patient→recording→prediction→explanation links verified.

## 5. Health evidence

Live `curl` response is captured in [`../evidence/phase6/health_check.json`](../evidence/phase6/health_check.json): `status: healthy`; `database` up (critical, `sql_select_1`); `mqtt_broker` up (non-critical, `tcp_connect`, `127.0.0.1:1883`); `frozen_models` up (non-critical, `manifest_sha256_and_artifacts`, "manifest SHA-256 verified; artifacts loaded").

## 6. Defects found and fixed during Phase 6

- **Health regression after settings/bootstrap edits:** the application factory could abort on database failure; `init_db()` was made tolerant and `/api/v1/health` now reports `unhealthy`/503. `MAX_CONTENT_LENGTH` was restored to `1024 * 1024`.
- **Unassigned device / patient mirror gap:** `current_patient_id()` now raises `DEVICE_UNASSIGNED` instead of returning `None`; the HTTP telemetry mirror is restricted to clinician/admin; MQTT ECG handling rejects unassigned devices. Regression test added.
- **Non-deterministic demo replay:** the demo now uses `PHASE6_REPLAY_ECG_ID` (default `3`) to select a PTB-XL record that produces a completed wearable prediction and a fresh SHAP explanation.
- **Coverage accounting:** the RTM and `PROJECT_STATUS.md` previously quoted 262 tests / 55%; the latest verified run is **280 tests / 58%**.

## 7. Regression and coverage status

Phase 6 did not retrain models or modify Phase 2–5 artefacts. The full suite was re-run after the final health/settings/bootstrap edits; all suites passed. The 58% figure uses the broad `backend+ml_engine` denominator that includes Phase 4 orchestration/report/figure modules (which were not exercised in this run), consistent with the accounting note in `CHANGELOG.md` 0.2.0.

## 8. Research limits

No test or demo result in this report constitutes clinical validation. PTB-XL is a public research dataset; telemetry is synthetic; explanations describe an uncalibrated estimator in positive-class probability space. No ACS, deterioration, diagnostic or end-to-end alert-latency claim is made. See [research limitations](../requirements/research-limitations.md) and [Phase 6 architecture](../architecture/phase6-backend-integration.md#9-research-limits-carried-forward).
