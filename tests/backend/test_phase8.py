"""Focused Phase 8 contextual-monitoring and API-readiness tests.

All ECG scores asserted here come from the frozen Phase 4 model on real PTB-XL
records (ecg_id 3 below threshold, ecg_id 17 above threshold). No score or
explanation is fabricated.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from backend.database.models.clinical import Alert, ECGRecording, Notification
from backend.database.models.enums import UserRole
from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db
from backend.services.contextual.engine import evaluate
from backend.services.contextual.policy import load_policy
from backend.services.contextual.service import resolve_alert
from backend.services.ecg import load_ptbxl_replay_window
from backend.services.security import hash_password

CLINICIAN = "clinician@cardiomonitoring.local"
PATIENT = "patient@cardiomonitoring.local"
PASSWORD = "TestDemoPass!2026"
BELOW_ID = 3
ABOVE_ID = 17
EXPECTED_BELOW = 0.13908850177418533
EXPECTED_ABOVE = 0.2746845245952815
THRESHOLD = 0.15085023184503468


def _patients(client, headers):
    return client.get("/api/v1/patients", headers=headers).get_json()["data"]["items"]


def _patient_id(client, headers, display_code="CMP-2026-0001"):
    return next(p["patient_id"] for p in _patients(client, headers) if p["display_code"] == display_code)


def _create_prediction(client, headers, patient_id: str, ecg_id: int) -> dict:
    raw = load_ptbxl_replay_window(ecg_id)
    response = client.post(
        "/api/v1/ecg",
        headers=headers,
        json={
            "patient_id": patient_id,
            "pathway": "B_single_lead",
            "model_id": "B_single_lead__random_forest__v1",
            "sampling_frequency_hz": raw["fs_hz"],
            "leads": raw["leads"],
            "units": raw["units"],
            "samples_mv": raw["samples_mv"],
        },
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]["prediction"]


def _clean_context(**overrides):
    context = {
        "patient_id": "test-patient",
        "device_id": "cm-sim-000001",
        "signal_quality": "good",
        "sensor_availability": {"heart_rate": True, "spo2": True, "skin_temperature": True},
        "missing_reasons": {},
        "device_state": "online",
        "battery_percent": 88.0,
        "activity_class": "rest",
        "symptoms": [],
        "measured_at": datetime.now(UTC).isoformat(),
        "now": datetime.now(UTC).isoformat(),
    }
    context.update(overrides)
    return context


def _review(client, headers, patient_id: str, **overrides):
    body = {
        "patient_id": patient_id,
        "device_id": "cm-sim-000001",
        "signal_quality": "good",
        "sensor_availability": {"heart_rate": True, "spo2": True, "skin_temperature": True},
        "missing_reasons": {},
        "device_state": "online",
        "battery_percent": 88.0,
        "symptoms": [],
        "measured_at": datetime.now(UTC).isoformat(),
    }
    body.update(overrides)
    return client.post("/api/v1/contextual/review", headers=headers, json=body)


def _codes(result) -> set[str]:
    return {f["reason_code"] for f in result.get_json()["data"]["evaluation"]["findings"]}


def test_policy_versioning_and_validation(tmp_path):
    policy = load_policy(refresh=True)
    assert policy.identifier == "cardiomon-contextual-research@1.0.0"
    assert policy.public_dict()["version"] == "1.0.0"
    assert set(policy.reason_codes) >= {
        "ECG_SCORE_ABOVE_FROZEN_THRESHOLD",
        "ECG_SIGNAL_INSUFFICIENT",
        "PHYSIOLOGICAL_DATA_MISSING",
        "MONITORING_DATA_STALE",
        "SENSOR_DISCONNECTED",
        "DEVICE_CONNECTIVITY_INTERRUPTION",
        "BATTERY_LOW",
        "SYMPTOM_REQUIRES_REVIEW",
    }
    bad = json.loads((Path(__file__).resolve().parents[2] / "config" / "contextual_policy.json").read_text())
    bad["thresholds"]["critical_battery_percent"] = 99
    path = tmp_path / "bad_policy.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(APIError):
        load_policy(path)


def test_engine_uses_frozen_threshold_and_never_merges_probability():
    policy = load_policy()
    above = evaluate(
        _clean_context(
            prediction={
                "prediction_id": "p-1",
                "status": "completed",
                "score": EXPECTED_ABOVE,
                "threshold": THRESHOLD,
                "predicted_class": 1,
                "model_id": "B_single_lead__random_forest__v1",
                "pathway": "B_single_lead",
            },
            activity_class="high_motion",
            signal_quality="poor",
        ),
        policy,
    )
    codes = {f.reason_code for f in above.findings}
    assert "ECG_SCORE_ABOVE_FROZEN_THRESHOLD" in codes
    assert "ECG_SIGNAL_INSUFFICIENT" not in codes  # completed score takes precedence; not suppressed by quality
    finding = next(f for f in above.findings if f.reason_code == "ECG_SCORE_ABOVE_FROZEN_THRESHOLD")
    assert finding.observations["frozen_threshold"] == THRESHOLD
    assert finding.observations["activity_class"] == "high_motion"
    assert "risk_probability" not in json.dumps(above.to_dict())

    below = evaluate(
        _clean_context(
            prediction={
                "prediction_id": "p-2",
                "status": "completed",
                "score": EXPECTED_BELOW,
                "threshold": THRESHOLD,
                "predicted_class": 0,
            }
        ),
        policy,
    )
    assert below.findings == ()


def test_engine_missing_zero_preservation_stale_sensors_battery_and_symptoms():
    policy = load_policy()
    stale_time = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    result = evaluate(
        _clean_context(
            measured_at=stale_time,
            heart_rate=0.0,
            missing_reasons={"spo2": "sensor_disconnected", "skin_temperature": "sensor_absent"},
            sensor_availability={"heart_rate": True, "spo2": False, "skin_temperature": False},
            battery_percent=9.0,
            device_state="offline",
            symptoms=[{"symptom_code": "chest_pain", "severity": 3, "reported_at": stale_time}],
        ),
        policy,
    )
    codes = {f.reason_code for f in result.findings}
    assert codes == {
        "PHYSIOLOGICAL_DATA_MISSING",
        "MONITORING_DATA_STALE",
        "SENSOR_DISCONNECTED",
        "DEVICE_CONNECTIVITY_INTERRUPTION",
        "BATTERY_LOW",
        "SYMPTOM_REQUIRES_REVIEW",
    }
    assert "heart_rate" not in result.findings[0].observations["missing_reasons"]  # 0 is a real value


def test_contextual_review_creates_alert_with_real_prediction_and_shap(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = _patient_id(client, headers)
    prediction = _create_prediction(client, headers, patient_id, ABOVE_ID)
    assert prediction["score"] == pytest.approx(EXPECTED_ABOVE)
    assert prediction["predicted_class"] == 1
    explanation = client.post(
        f"/api/v1/predictions/{prediction['prediction_id']}/explanations", headers=headers, json={"method": "SHAP"}
    ).get_json()["data"]
    assert explanation["status"] == "completed"

    review = _review(client, headers, patient_id, prediction_id=prediction["prediction_id"])
    assert review.status_code == 201, review.get_json()
    data = review.get_json()["data"]
    codes = {f["reason_code"] for f in data["evaluation"]["findings"]}
    assert "ECG_SCORE_ABOVE_FROZEN_THRESHOLD" in codes
    created = [a for a in data["alerts"] if a["reason_code"] == "ECG_SCORE_ABOVE_FROZEN_THRESHOLD"]
    assert len(created) == 1
    assert created[0]["priority"] == "high"

    with client.application.app_context():
        alert = db.session.get(Alert, created[0]["alert_id"])
        assert alert.prediction_id == prediction["prediction_id"]
        assert alert.details["evidence"]["explanation_id"] == explanation["explanation_id"]
        assert alert.details["rule_version"] == "cardiomon-contextual-research@1.0.0"
        assert alert.details["label"].startswith("RESEARCH MONITORING EVENT")
        assert (
            db.session.scalar(
                db.select(db.func.count())
                .select_from(Notification)
                .where(Notification.alert_id == alert.id, Notification.is_read.is_(False))
            )
            == 2
        )  # clinician + patient, in-system only

    history = client.get(f"/api/v1/alerts/{alert.id}/history", headers=headers)
    assert history.status_code == 200
    assert history.get_json()["data"]["transitions"][0]["action"] == "created"


def test_dedupe_escalation_and_resolution_lifecycle(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = _patient_id(client, headers)
    first = _review(client, headers, patient_id, battery_percent=9.0).get_json()["data"]
    battery_alerts = [a for a in first["alerts"] if a["reason_code"] == "BATTERY_LOW"]
    assert len(battery_alerts) == 1
    alert_id = battery_alerts[0]["alert_id"]

    for _ in range(2):
        repeat = _review(client, headers, patient_id, battery_percent=9.0).get_json()["data"]
        repeated = [a for a in repeat["alerts"] if a["reason_code"] == "BATTERY_LOW"]
        assert repeated[0]["action"] == "repeated"
    with client.application.app_context():
        alert = db.session.get(Alert, alert_id)
        assert alert.details["repeat_count"] == 3
        assert alert.priority == "medium"  # escalated from informational after 3 repeats
        actions = [t["action"] for t in alert.details["transitions"]]
        assert actions.count("repeated") == 2
        assert all(t.get("clinical_recovery_claimed") is not True for t in alert.details["transitions"])
        result = resolve_alert(alert, actor_user_id=None, notes="Battery replaced on bench; no clinical claim.")
    assert result["status"] == "resolved"
    assert result["transitions"][-1]["action"] == "resolved_manually"
    assert client.get(f"/api/v1/alerts/{alert_id}/history", headers=headers).get_json()["data"]["status"] == "resolved"


def test_threshold_only_vs_contextual_controlled_comparison(app, client, seeded, auth_headers):
    """Contextual cooldown consolidates repeats; threshold-only would create one alert each time."""
    headers = auth_headers(CLINICIAN)
    patient_id = _patient_id(client, headers)
    prediction = _create_prediction(client, headers, patient_id, ABOVE_ID)
    repeat_inputs = [
        _clean_context(
            patient_id=patient_id,
            prediction={
                "prediction_id": prediction["prediction_id"],
                "status": "completed",
                "score": EXPECTED_ABOVE,
                "threshold": THRESHOLD,
                "predicted_class": 1,
                "model_id": prediction["model_id"],
                "pathway": prediction["pathway"],
            },
        )
        for _ in range(4)
    ]
    with app.app_context():
        from backend.services.contextual.service import evaluate_and_persist

        ids = []
        for context in repeat_inputs:
            result = evaluate_and_persist(context, actor_user_id=None)
            ids.append(result["alerts"][0]["alert_id"])
        assert len(set(ids)) == 1  # 1 contextual alert from 4 identical windows
        alert = db.session.get(Alert, ids[0])
        assert alert.details["repeat_count"] == 4
        threshold_only_count = len(repeat_inputs)  # baseline: threshold-only fires every window
    assert threshold_only_count == 4
    assert len(set(ids)) < threshold_only_count
    assert client.get("/api/v1/contextual/policy", headers=headers).get_json()["data"]["version"] == "1.0.0"


def test_stored_mqtt_mv_recording_inference_and_adc_rejection(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = _patient_id(client, headers)
    raw = load_ptbxl_replay_window(BELOW_ID)
    with client.application.app_context():
        recording = ECGRecording(
            patient_id=patient_id,
            measured_at=datetime.now(UTC),
            sampling_frequency_hz=100,
            lead_name="II",
            sample_count=1000,
            waveform_json={
                "samples": raw["samples_mv"],
                "unit": "mV",
                "leads": raw["leads"],
                "quality": {"class": "good"},
            },
            signal_quality="good",
            data_origin="public_dataset",
            delivery_mode="replay",
            source_ref={"ecg_id": BELOW_ID, "filename_lr": raw["filename_lr"]},
            processing_status="received",
        )
        db.session.add(recording)
        db.session.commit()
        recording_id = recording.id
    response = client.post(
        f"/api/v1/ecg/{recording_id}/infer",
        headers=headers,
        json={"pathway": "B_single_lead", "model_id": "B_single_lead__random_forest__v1"},
    )
    assert response.status_code == 201, response.get_json()
    prediction = response.get_json()["data"]["prediction"]
    assert prediction["score"] == pytest.approx(EXPECTED_BELOW)
    assert prediction["status"] == "completed"

    with client.application.app_context():
        adc_recording = db.session.get(ECGRecording, recording_id)
        adc_recording.waveform_json = {**adc_recording.waveform_json, "unit": "adc_counts"}
        db.session.commit()
    rejected = client.post(
        f"/api/v1/ecg/{recording_id}/infer",
        headers=headers,
        json={"pathway": "B_single_lead", "model_id": "B_single_lead__random_forest__v1"},
    )
    assert rejected.status_code == 422
    assert rejected.get_json()["error"]["code"] == "VALIDATION_ERROR"


def test_frontend_readiness_and_patient_access_control(client, seeded, auth_headers):
    clinician = auth_headers(CLINICIAN)
    patient = auth_headers(PATIENT)
    patient_id = _patient_id(client, clinician)
    prediction = _create_prediction(client, clinician, patient_id, BELOW_ID)
    explanation = client.post(
        f"/api/v1/predictions/{prediction['prediction_id']}/explanations", headers=clinician, json={"method": "SHAP"}
    ).get_json()["data"]

    monitoring = client.get(f"/api/v1/patients/{patient_id}/monitoring", headers=clinician)
    assert monitoring.status_code == 200
    data = monitoring.get_json()["data"]
    assert data["latest_model_result"]["prediction_id"] == prediction["prediction_id"]
    assert data["latest_model_result"]["shap_explanation_id"] == explanation["explanation_id"]
    assert "sensor_availability" in data["latest_reading"]
    assert "active_alerts" in data
    assert client.get(f"/api/v1/patients/{patient_id}/monitoring", headers=patient).status_code == 200

    patient_view = client.get(f"/api/v1/explanations/{explanation['explanation_id']}/patient-view", headers=patient)
    assert patient_view.status_code == 200
    assert "not a medical diagnosis" in patient_view.get_json()["data"]["patient_summary"].lower()
    assert client.post("/api/v1/contextual/review", headers=patient, json={"patient_id": patient_id}).status_code == 403

    with client.application.app_context():
        other_user = User(
            name="Other Patient",
            email="other.patient@cardiomonitoring.local",
            password_hash=hash_password(PASSWORD),
            role=UserRole.patient,
        )
        db.session.add(other_user)
        db.session.flush()
        from backend.database.models.patient import PatientProfile

        other_patient = db.session.scalar(
            db.select(PatientProfile).where(PatientProfile.display_code == "CMP-2026-0002")
        )
        other_patient.user_id = other_user.id
        db.session.commit()
    other_headers = auth_headers("other.patient@cardiomonitoring.local")
    assert client.get(f"/api/v1/patients/{patient_id}/monitoring", headers=other_headers).status_code == 403
    denied = client.get(f"/api/v1/explanations/{explanation['explanation_id']}/patient-view", headers=other_headers)
    assert denied.status_code == 403


def test_patient_ecg_recording_list_is_metadata_only_and_access_controlled(client, seeded, auth_headers):
    clinician = auth_headers(CLINICIAN)
    patient = auth_headers(PATIENT)
    patient_id = _patient_id(client, clinician)
    other_id = _patient_id(client, clinician, "CMP-2026-0002")
    prediction = _create_prediction(client, clinician, patient_id, BELOW_ID)

    listed = client.get(f"/api/v1/patients/{patient_id}/ecg", headers=clinician)
    assert listed.status_code == 200
    items = listed.get_json()["data"]["items"]
    assert items and items[0]["prediction_id"] == prediction["prediction_id"]
    assert "samples" not in items[0] and "waveform" not in items[0]
    assert items[0]["sampling_frequency_hz"] == 100

    assert client.get(f"/api/v1/patients/{patient_id}/ecg", headers=patient).status_code == 200
    assert client.get(f"/api/v1/patients/{other_id}/ecg", headers=patient).status_code == 403
