"""Focused Phase 6 security, ingestion, inference and explainability tests."""

from __future__ import annotations

import copy
import json
import secrets
import time
from pathlib import Path

import pytest

from backend.config.settings import load_settings
from backend.errors import APIError
from backend.extensions import db
from backend.services.ecg import load_ptbxl_replay_window
from backend.services.model_registry import (
    ALLOWED_MODELS,
    MANIFEST_PATH,
    MANIFEST_SHA_PATH,
    get_model_spec,
    sha256_file,
)

CLINICIAN = "clinician@cardiomonitoring.local"
PATIENT = "patient@cardiomonitoring.local"
PASSWORD = "TestDemoPass!2026"


def _patients(client, headers):
    return client.get("/api/v1/patients", headers=headers).get_json()["data"]["items"]


def _api_error(response):
    return response.get_json()["error"]["code"]


def test_auth_invalid_credentials_and_validation(client, seeded):
    assert client.post("/api/v1/auth/login", json={"email": CLINICIAN, "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={}).status_code == 422
    with client.application.app_context():
        from backend.database.models.user import User

        user = db.session.scalar(db.select(User).where(User.email == CLINICIAN))
        assert user.password_hash != PASSWORD
        assert user.password_hash.startswith("pbkdf2:")


def test_token_refresh_and_revocation(client, seeded):
    login = client.post("/api/v1/auth/login", json={"email": CLINICIAN, "password": PASSWORD}).get_json()["data"]
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    refresh = client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {login['refresh_token']}"})
    assert refresh.status_code == 200
    assert refresh.get_json()["data"]["refresh_token"] != login["refresh_token"]
    assert (
        client.post("/api/v1/auth/refresh", headers={"Authorization": f"Bearer {login['refresh_token']}"}).status_code
        == 401
    )
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert _api_error(client.get("/api/v1/auth/me", headers=headers)) == "TOKEN_REVOKED"


def test_role_permissions_and_patient_isolation(client, seeded, auth_headers):
    clinician = auth_headers(CLINICIAN)
    patient = auth_headers(PATIENT)
    patients = _patients(client, clinician)
    assert len(patients) == 3
    own = next(p for p in patients if p["display_code"] == "CMP-2026-0001")
    other = next(p for p in patients if p["display_code"] == "CMP-2026-0002")
    assert client.get(f"/api/v1/patients/{own['patient_id']}/summary", headers=patient).status_code == 200
    denied = client.get(f"/api/v1/patients/{other['patient_id']}/summary", headers=patient)
    assert denied.status_code == 403 and _api_error(denied) == "FORBIDDEN"
    assert client.get("/api/v1/devices", headers=patient).status_code == 403
    assert client.post("/api/v1/patients", headers=patient, json={}).status_code == 403


def test_device_registration_and_assignment(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    created = client.post(
        "/api/v1/devices",
        headers=headers,
        json={"device_id": "cm-sim-000099", "device_type": "simulator", "is_simulated": True},
    )
    assert created.status_code == 201
    assert (
        client.post(
            "/api/v1/devices",
            headers=headers,
            json={"device_id": "cm-sim-000099", "device_type": "simulator"},
        ).status_code
        == 409
    )
    patient_id = _patients(client, headers)[0]["patient_id"]
    assigned = client.post("/api/v1/devices/cm-sim-000099/assign", headers=headers, json={"patient_id": patient_id})
    assert assigned.status_code == 200
    assert assigned.get_json()["data"]["assigned_patient_id"] == patient_id


def _vitals(seq: int = 900) -> dict:
    return {
        "schema": "cardiomon.vitals.v1",
        "device_id": "cm-sim-000001",
        "boot_id": 7,
        "seq": seq,
        "window_start_ms": int(time.time() * 1000) - 5000,
        "window_s": 5,
        "time_source": "sntp",
        "heart_rate": {"value": 0.0, "unit": "bpm", "method": "ecg_r_peak"},
        "spo2": {"value": None, "unit": "percent", "method": "ppg_max30102", "missing_reason": "warming_up"},
        "skin_temperature": {"value": 33.4, "unit": "degC", "method": "ds18b20"},
        "activity": {"class": "rest", "movement_index": {"value": 0.0, "unit": "milli_g"}},
        "data_origin": "simulated",
        "delivery_mode": "live",
    }


def test_telemetry_validation_missing_values_and_dedupe(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    rejected = copy.deepcopy(_vitals())
    rejected["heart_rate"]["value"] = None
    rejected["spo2"]["value"] = None
    rejected["skin_temperature"]["value"] = None
    rejected["activity"] = None
    assert client.post("/api/v1/telemetry/vitals", headers=headers, json=rejected).status_code == 422

    first = client.post("/api/v1/telemetry/vitals", headers=headers, json=_vitals())
    assert first.status_code == 201
    duplicate = client.post("/api/v1/telemetry/vitals", headers=headers, json=_vitals())
    assert duplicate.status_code == 200 and duplicate.get_json()["data"]["duplicate"] is True
    with client.application.app_context():
        from backend.database.models.clinical import TelemetryReading

        readings = db.session.scalars(
            db.select(TelemetryReading).where(TelemetryReading.boot_id == 7, TelemetryReading.seq == 900)
        ).all()
        assert len(readings) == 1
        assert readings[0].heart_rate_bpm == 0.0
        assert readings[0].spo2_percent is None
        assert readings[0].missing_reasons["spo2"] == "warming_up"


def test_telemetry_rejects_unassigned_device_and_patient_http_mirror(app, client, seeded, auth_headers):
    with app.app_context():
        from backend.database.models.device import Device
        from backend.database.models.enums import DeviceStatus, DeviceType

        db.session.add(
            Device(
                device_id="cm-sim-000098",
                name="Unassigned test simulator",
                device_type=DeviceType.simulator,
                status=DeviceStatus.active,
                is_simulated=True,
                data_source="simulated",
            )
        )
        db.session.commit()

    unassigned = _vitals(seq=901)
    unassigned["device_id"] = "cm-sim-000098"
    rejected = client.post("/api/v1/telemetry/vitals", headers=auth_headers(CLINICIAN), json=unassigned)
    assert rejected.status_code == 403 and _api_error(rejected) == "DEVICE_UNASSIGNED"

    denied = client.post("/api/v1/telemetry/vitals", headers=auth_headers(PATIENT), json=_vitals(seq=902))
    assert denied.status_code == 403 and _api_error(denied) == "FORBIDDEN"


def test_manifest_checksum_and_explicit_model_registry():
    assert MANIFEST_PATH.exists() and MANIFEST_SHA_PATH.exists()
    sidecar = MANIFEST_SHA_PATH.read_text().split()[0]
    assert sidecar == sha256_file(MANIFEST_PATH)
    for pathway, model_id in ALLOWED_MODELS.items():
        spec = get_model_spec(pathway, model_id)
        assert sha256_file(spec.schema_path) == spec.schema_sha256
        assert len(spec.feature_names) in {45, 397}
        assert spec.schema_version == "1.0.0"
    with pytest.raises(APIError):
        get_model_spec("B_single_lead", ALLOWED_MODELS["A_multilead"])
    with pytest.raises(APIError):
        get_model_spec("A_multilead", ALLOWED_MODELS["A_multilead"] + "_bad")


def test_exact_feature_schema_validation_and_wrong_pathway(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = _patients(client, headers)[0]["patient_id"]
    spec = get_model_spec("B_single_lead", ALLOWED_MODELS["B_single_lead"])
    schema = json.loads(spec.schema_path.read_text())
    row = __import__("pandas").read_parquet(schema["file"]).iloc[0]
    features = {name: float(row[name]) for name in spec.feature_names}

    wrong = client.post(
        "/api/v1/ecg",
        headers=headers,
        json={
            "patient_id": patient_id,
            "pathway": "B_single_lead",
            "model_id": ALLOWED_MODELS["A_multilead"],
            "features": features,
        },
    )
    assert wrong.status_code == 422 and _api_error(wrong) == "WRONG_PATHWAY"

    missing = {k: v for k, v in features.items() if k != spec.feature_names[0]}
    bad = client.post(
        "/api/v1/ecg",
        headers=headers,
        json={
            "patient_id": patient_id,
            "pathway": "B_single_lead",
            "model_id": ALLOWED_MODELS["B_single_lead"],
            "feature_schema_version": "9.9.9",
            "features": missing,
        },
    )
    assert bad.status_code == 422 and _api_error(bad) == "FEATURE_SCHEMA_MISMATCH"

    good = client.post(
        "/api/v1/ecg",
        headers=headers,
        json={
            "patient_id": patient_id,
            "pathway": "B_single_lead",
            "model_id": ALLOWED_MODELS["B_single_lead"],
            "feature_schema_version": schema["schema_version"],
            "features": features,
        },
    )
    assert good.status_code == 201
    assert good.get_json()["data"]["prediction"]["status"] == "completed"
    assert good.get_json()["data"]["prediction"]["model_id"] == ALLOWED_MODELS["B_single_lead"]
    assert float(good.get_json()["data"]["prediction"]["threshold"]) == pytest.approx(0.15085023184503468)


def test_raw_ptbxl_replay_inference_persistence_and_explanations(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = next(p["patient_id"] for p in _patients(client, headers) if p["display_code"] == "CMP-2026-0001")
    raw = load_ptbxl_replay_window(1)
    body = {
        "patient_id": patient_id,
        "pathway": "B_single_lead",
        "model_id": ALLOWED_MODELS["B_single_lead"],
        "sampling_frequency_hz": raw["fs_hz"],
        "leads": raw["leads"],
        "units": raw["units"],
        "samples_mv": raw["samples_mv"],
    }
    response = client.post("/api/v1/ecg", headers=headers, json=body)
    assert response.status_code == 201, response.get_json()
    data = response.get_json()["data"]
    assert data["mode"] == "raw_ecg"
    prediction = data["prediction"]
    assert prediction["status"] == "completed"
    assert prediction["model_id"] == ALLOWED_MODELS["B_single_lead"]
    assert prediction["score"] == pytest.approx(0.0625157356363584)
    assert prediction["predicted_class"] == 0
    assert prediction["input_quality"]["mode"] == "raw_ecg"
    assert prediction["input_quality"]["preprocessing_ms"] > 0
    assert prediction["input_quality"]["feature_extraction_ms"] > 0
    assert prediction["input_quality"]["model_inference_ms"] > 0
    prediction_id = prediction["prediction_id"]

    retrieved = client.get(f"/api/v1/predictions/{prediction_id}", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.get_json()["data"]["prediction_id"] == prediction_id

    explanation = client.post(
        f"/api/v1/predictions/{prediction_id}/explanations", headers=headers, json={"method": "SHAP"}
    )
    assert explanation.status_code == 201
    ex = explanation.get_json()["data"]
    assert ex["status"] == "completed"
    assert ex["output_space"] and "uncalibrated" in ex["output_space"]
    fetched = client.get(f"/api/v1/explanations/{ex['explanation_id']}", headers=headers)
    assert fetched.status_code == 200

    patient_headers = auth_headers(PATIENT)
    assert client.get(f"/api/v1/predictions/{prediction_id}", headers=patient_headers).status_code == 200
    assert client.get(f"/api/v1/explanations/{ex['explanation_id']}", headers=patient_headers).status_code == 200

    # A second patient cannot access another patient's explanation, including via a cached payload.
    other_patient_id = next(p["patient_id"] for p in _patients(client, headers) if p["display_code"] == "CMP-2026-0003")
    other_raw = {**body, "patient_id": other_patient_id}
    other_created = client.post("/api/v1/ecg", headers=headers, json=other_raw)
    other_prediction_id = other_created.get_json()["data"]["prediction"]["prediction_id"]
    other_ex = client.post(
        f"/api/v1/predictions/{other_prediction_id}/explanations", headers=headers, json={"method": "SHAP"}
    ).get_json()["data"]
    assert other_ex["cache_hit"] is True
    denied = client.get(f"/api/v1/explanations/{other_ex['explanation_id']}", headers=patient_headers)
    assert denied.status_code == 403

    lime = client.post(f"/api/v1/predictions/{prediction_id}/explanations", headers=headers, json={"method": "LIME"})
    assert lime.status_code == 201 and lime.get_json()["data"]["status"] == "completed"


def test_explanation_failure_is_explicit(client, seeded, auth_headers, monkeypatch):
    headers = auth_headers(CLINICIAN)
    patient_id = _patients(client, headers)[0]["patient_id"]
    spec = get_model_spec("B_single_lead", ALLOWED_MODELS["B_single_lead"])
    schema = json.loads(spec.schema_path.read_text())
    row = __import__("pandas").read_parquet(schema["file"]).iloc[0]
    features = {name: float(row[name]) for name in spec.feature_names}
    created = client.post(
        "/api/v1/ecg",
        headers=headers,
        json={
            "patient_id": patient_id,
            "pathway": "B_single_lead",
            "model_id": ALLOWED_MODELS["B_single_lead"],
            "features": features,
        },
    )
    prediction_id = created.get_json()["data"]["prediction"]["prediction_id"]
    monkeypatch.setattr(
        "ml_engine.explainability.service.ExplanationService.explain",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    failed = client.post(f"/api/v1/predictions/{prediction_id}/explanations", headers=headers, json={"method": "SHAP"})
    assert failed.status_code == 201
    assert failed.get_json()["data"]["status"] == "failed"
    assert "boom" in failed.get_json()["data"]["failure_reason"]


def test_clinical_workflows_and_dashboard(client, seeded, auth_headers):
    headers = auth_headers(CLINICIAN)
    patient_id = _patients(client, headers)[0]["patient_id"]
    alerts = client.get("/api/v1/alerts", headers=headers).get_json()["data"]["items"]
    assert len(alerts) >= 1
    ack = client.post(f"/api/v1/alerts/{alerts[0]['id']}/acknowledge", headers=headers)
    assert ack.status_code == 200 and ack.get_json()["data"]["status"] == "acknowledged"

    symptom = client.post(
        f"/api/v1/patients/{patient_id}/symptoms",
        headers=headers,
        json={"symptom_code": "fatigue", "severity": 2},
    )
    assert symptom.status_code == 201
    weight = client.post(f"/api/v1/patients/{patient_id}/weights", headers=headers, json={"weight_kg": 72.5})
    assert weight.status_code == 201
    assert client.get(f"/api/v1/patients/{patient_id}/weights", headers=headers).status_code == 200
    summary = client.get("/api/v1/dashboard/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.get_json()["data"]["totals"]["patients"] == 3


def test_fresh_sqlite_schema_constraints(tmp_path):
    database = tmp_path / "fresh.db"
    settings = load_settings("development", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{database}"})
    app = __import__("backend.app", fromlist=["create_app"]).create_app("development", settings)
    with app.app_context():
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError

        assert database.exists()
        assert len(db.metadata.tables) >= 14
        assert not db.session.execute(text("PRAGMA foreign_key_check")).fetchall()
        invalid_insert = (
            "INSERT INTO telemetry_readings "
            "(id, device_id, measured_at, received_at, stream, data_origin, delivery_mode) "
            "VALUES ('x','missing',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'vitals','simulated','live')"
        )
        with pytest.raises(IntegrityError):
            db.session.execute(text(invalid_insert))
            db.session.commit()


def test_database_relationships_and_audit_persistence(app, seeded, auth_headers):
    auth_headers(CLINICIAN)  # login creates an audit event
    with app.app_context():
        from backend.database.models.auth import RevokedToken
        from backend.database.models.clinical import Alert, AuditLog
        from backend.database.models.device import Device, DeviceAssignment
        from backend.database.models.patient import PatientProfile

        device = db.session.scalar(db.select(Device).where(Device.device_id == "cm-sim-000001"))
        assignment = db.session.scalar(db.select(DeviceAssignment).where(DeviceAssignment.device_id == device.id))
        patient = db.session.get(PatientProfile, assignment.patient_id)
        assert patient.display_code == "CMP-2026-0001"
        assert (
            db.session.scalar(db.select(db.func.count()).select_from(Alert).where(Alert.patient_id == patient.id)) >= 1
        )
        assert db.session.scalar(db.select(db.func.count()).select_from(AuditLog)) >= 1
        db.session.add(RevokedToken(jti="phase6-test-jti", token_type="access", user_id=patient.user_id, reason="test"))
        db.session.commit()
        assert db.session.scalar(db.select(RevokedToken).where(RevokedToken.jti == "phase6-test-jti")) is not None


def test_mqtt_ingestion_via_broker(tmp_path, monkeypatch):
    """Publish one vitals message; the dedicated subscriber persists it exactly once."""
    import os
    import subprocess
    import sys

    import paho.mqtt.publish as publish

    port_env = os.getenv("MQTT_PORT", "1883")
    try:
        publish.single("cardiomon/v1/system/test/phase6", "skip", hostname="127.0.0.1", port=int(port_env))
    except Exception:  # noqa: BLE001 - any publish failure means the local broker is unavailable
        pytest.skip("local Mosquitto broker is not running")

    database = tmp_path / "mqtt.db"
    db_url = f"sqlite:///{database}"
    monkeypatch.setenv("CARDIOMON_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "phase6-mqtt-test-secret-0123456789abcdef")
    monkeypatch.setenv("JWT_SECRET_KEY", "phase6-mqtt-test-jwt-secret-0123456789abcdef")
    mqtt_app = __import__("backend.app", fromlist=["create_app"]).create_app("development")
    # The broker is shared with any running demo subscriber, so publish under a device ID that exists only in
    # this temporary database; otherwise the zero-valued fixture is also ingested into the live demo database.
    demo_device_ids = {"cm-sim-000001", "cm-sim-000002", "cm-sim-000003"}
    test_device_id = next(d for d in (f"cm-sim-{secrets.token_hex(3)}" for _ in range(10)) if d not in demo_device_ids)
    with mqtt_app.app_context():
        from backend.database.models.device import Device
        from backend.services.demo import seed_demo

        seed_demo(environment="testing")
        device = db.session.scalar(db.select(Device).where(Device.device_id == "cm-sim-000001"))
        device.device_id = test_device_id
        db.session.commit()
        seeded_ids = set(db.session.scalars(db.select(Device.device_id)))
    assert test_device_id in seeded_ids
    assert not seeded_ids & {"cm-sim-000001"}, "broker test must not publish as the live demo device"

    env = {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
        "MQTT_HOST": "127.0.0.1",
        "MQTT_PORT": port_env,
        "FLASK_ENV": "development",
        "DATABASE_URL": db_url,
        "SECRET_KEY": "phase6-mqtt-test-secret-0123456789abcdef",
        "JWT_SECRET_KEY": "phase6-mqtt-test-jwt-secret-0123456789abcdef",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "backend.mqtt_ingest"],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        time.sleep(1.5)
        payload = {**_vitals(seq=777), "device_id": test_device_id}
        topic = f"cardiomon/v1/devices/{test_device_id}/vitals"
        publish.single(topic, json.dumps(payload), hostname="127.0.0.1", port=int(port_env), qos=1)
        publish.single(topic, json.dumps(payload), hostname="127.0.0.1", port=int(port_env), qos=1)
        deadline = time.time() + 5
        found = None
        with mqtt_app.app_context():
            from backend.database.models.clinical import TelemetryReading

            while time.time() < deadline:
                found = db.session.scalar(
                    db.select(TelemetryReading).where(TelemetryReading.boot_id == 7, TelemetryReading.seq == 777)
                )
                if found:
                    break
                time.sleep(0.2)
        if found is None:
            proc.terminate()
            output = proc.communicate(timeout=5)[0]
            pytest.fail(f"MQTT ingestion did not persist message. Subscriber output:\n{output}")
        with mqtt_app.app_context():
            count = db.session.scalar(
                db.select(db.func.count())
                .select_from(TelemetryReading)
                .where(TelemetryReading.boot_id == 7, TelemetryReading.seq == 777)
            )
        assert count == 1
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def test_offline_device_can_report_reconnection(tmp_path, monkeypatch):
    """A registered device marked offline must accept its own 'online' status (no broker needed)."""
    monkeypatch.setenv("CARDIOMON_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'reconnect.db'}")
    monkeypatch.setenv("SECRET_KEY", "phase6-reconnect-secret-0123456789abcdef")
    monkeypatch.setenv("JWT_SECRET_KEY", "phase6-reconnect-jwt-secret-0123456789abcdef")
    monkeypatch.setenv("FLASK_ENV", "development")
    from backend.database.models.device import Device
    from backend.mqtt_ingest import Subscriber
    from backend.services.demo import seed_demo

    sub = Subscriber(host="127.0.0.1", port=1)
    topic = "cardiomon/v1/devices/cm-sim-000001/status"
    with sub.app.app_context():
        seed_demo(environment="testing")
    sub._handle(topic, "status", {"device_id": "cm-sim-000001", "state": "offline"}, int(time.time() * 1000))
    with sub.app.app_context():
        assert db.session.scalar(db.select(Device.status).where(Device.device_id == "cm-sim-000001")) == "inactive"
    sub._handle(topic, "vitals", _vitals(seq=901), int(time.time() * 1000))
    sub._handle(topic, "status", {"device_id": "cm-sim-000001", "state": "online"}, int(time.time() * 1000))
    with sub.app.app_context():
        assert db.session.scalar(db.select(Device.status).where(Device.device_id == "cm-sim-000001")) == "active"
        from backend.database.models.clinical import TelemetryReading

        assert db.session.scalar(db.select(TelemetryReading).where(TelemetryReading.seq == 901)) is None


def test_mqtt_ecg_ingest_preserves_dataset_provenance(tmp_path, monkeypatch):
    """Ingest must keep the replay's PTB-XL ecg_id/filename_lr alongside the MQTT identity."""
    monkeypatch.setenv("CARDIOMON_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'provenance.db'}")
    monkeypatch.setenv("SECRET_KEY", "phase6-provenance-secret-0123456789abcdef")
    monkeypatch.setenv("JWT_SECRET_KEY", "phase6-provenance-jwt-secret-0123456789abcdef")
    monkeypatch.setenv("FLASK_ENV", "development")
    from backend.database.models.clinical import ECGRecording
    from backend.mqtt_ingest import Subscriber
    from backend.services.demo import seed_demo

    sub = Subscriber(host="127.0.0.1", port=1)
    with sub.app.app_context():
        seed_demo(environment="testing")
    body = {
        "device_id": "cm-sim-000001",
        "boot_id": 7,
        "seq": 1,
        "fs_hz": 100,
        "n_samples": 3,
        "samples": [0.0, 0.1, 0.0],  # structural test fixture, not physiological data
        "unit": "mV",
        "source_ref": {"ecg_id": 17, "filename_lr": "records100/00000/00017_lr", "evil": "x"},
    }
    sub._persist_ecg("cardiomon/v1/devices/cm-sim-000001/ecg", body, int(time.time() * 1000))
    with sub.app.app_context():
        ref = db.session.scalar(db.select(ECGRecording.source_ref).where(ECGRecording.boot_id == 7))
    assert ref["ecg_id"] == 17
    assert ref["filename_lr"] == "records100/00000/00017_lr"
    assert ref["topic"].endswith("/ecg")
    assert "evil" not in ref
