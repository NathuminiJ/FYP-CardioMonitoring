#!/usr/bin/env python3
"""Deterministic Phase 6 backend demonstration.

All demo credentials come from CARDIOMON_DEMO_PASSWORD; no password is printed.
The script verifies/reuses the local Mosquitto listener, starts the dedicated
MQTT subscriber as a separate process, seeds a persistent SQLite database, and
executes the complete research workflow with measured processing latencies.

    CARDIOMON_DEMO_PASSWORD='...' PYTHONPATH=. .venv/bin/python scripts/demo_phase6.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import paho.mqtt.publish as publish

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app import create_app  # noqa: E402
from backend.config.settings import load_settings  # noqa: E402
from backend.extensions import db  # noqa: E402
from backend.services.ecg import load_ptbxl_replay_window  # noqa: E402
from backend.services.model_registry import ALLOWED_MODELS  # noqa: E402


def step(number: int, title: str) -> None:
    print(f"[{number:02d}] {title}")


def require(condition: bool, message: str, detail: Any = None) -> None:
    if condition:
        return
    if detail is None:
        raise SystemExit(message)
    raise SystemExit(f"{message}: {detail}")


def verify_broker(host: str, port: int) -> None:
    try:
        with socket.create_connection((host, port), timeout=1):
            print(f"Mosquitto listener verified at {host}:{port}")
    except OSError as exc:
        raise SystemExit(
            f"Local Mosquitto broker is not listening on {host}:{port}. Start it with "
            f"`mosquitto -c infrastructure/mqtt/mosquitto.dev.conf`. Original error: {exc}"
        ) from exc


def main() -> int:
    password = os.getenv("CARDIOMON_DEMO_PASSWORD")
    if not password:
        raise SystemExit("Set CARDIOMON_DEMO_PASSWORD in the local environment before running the demo.")
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    verify_broker(host, port)

    database = ROOT / "backend" / "instance" / "phase6_demo.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{database}"
    secret = os.getenv("SECRET_KEY", "local-demo-only-secret-change-me-0123456789")
    jwt_secret = os.getenv("JWT_SECRET_KEY", "local-demo-only-jwt-secret-change-me-0123456789")
    settings = load_settings(
        "development",
        {
            "SQLALCHEMY_DATABASE_URI": db_url,
            "SECRET_KEY": secret,
            "JWT_SECRET_KEY": jwt_secret,
        },
    )
    app = create_app("development", settings)
    client = app.test_client()

    step(1, "Initialise and seed demonstration database")
    with app.app_context():
        from backend.services.demo import seed_demo

        seeded = seed_demo(reset=True, environment="development")
    print(f"database={database} seeded={seeded['seeded']}")
    require(seeded["seeded"], "Demo seed failed")

    step(2, "Start dedicated MQTT subscriber process")
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT),
        "DATABASE_URL": db_url,
        "MQTT_HOST": host,
        "MQTT_PORT": str(port),
        "SECRET_KEY": secret,
        "JWT_SECRET_KEY": jwt_secret,
    }
    subscriber = subprocess.Popen(
        [sys.executable, "-m", "backend.mqtt_ingest"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(2)
    if subscriber.poll() is not None:
        raise SystemExit(f"MQTT subscriber exited early:\n{subscriber.stdout.read()}")

    try:
        step(3, "Authenticate as clinician")
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "clinician@cardiomonitoring.local", "password": password},
        )
        require(login.status_code == 200, "clinician login failed", login.get_json())
        headers = {"Authorization": f"Bearer {login.get_json()['data']['access_token']}"}
        patients = client.get("/api/v1/patients", headers=headers).get_json()["data"]["items"]
        patient = next(p for p in patients if p["display_code"] == "CMP-2026-0001")
        print(f"clinician authenticated; authorized patients={len(patients)}")

        step(4, "Publish labelled synthetic telemetry twice (QoS 1) and verify deduplication")
        vitals = {
            "schema": "cardiomon.vitals.v1",
            "device_id": "cm-sim-000001",
            "boot_id": 101,
            "seq": 9001,
            "window_start_ms": int(time.time() * 1000) - 5000,
            "window_s": 5,
            "time_source": "sntp",
            "heart_rate": {"value": 74.0, "unit": "bpm", "method": "ecg_r_peak"},
            "spo2": {"value": None, "unit": "percent", "missing_reason": "warming_up"},
            "skin_temperature": {"value": 33.4, "unit": "degC", "method": "ds18b20"},
            "activity": {"class": "rest", "movement_index": {"value": 0.0, "unit": "milli_g"}},
            "data_origin": "simulated",
            "delivery_mode": "live",
        }
        topic = "cardiomon/v1/devices/cm-sim-000001/vitals"
        received_ms = int(time.time() * 1000)
        for _ in range(2):
            publish.single(topic, json.dumps(vitals), hostname=host, port=port, qos=1)
        deadline = time.time() + 6
        telemetry_row = None
        with app.app_context():
            from backend.database.models.clinical import TelemetryReading

            while time.time() < deadline:
                telemetry_row = db.session.scalar(
                    db.select(TelemetryReading).where(TelemetryReading.boot_id == 101, TelemetryReading.seq == 9001)
                )
                if telemetry_row:
                    break
                time.sleep(0.2)
            count = db.session.scalar(
                db.select(db.func.count())
                .select_from(TelemetryReading)
                .where(TelemetryReading.boot_id == 101, TelemetryReading.seq == 9001)
            )
        if telemetry_row is None or count != 1:
            subscriber.terminate()
            detail = f"found={telemetry_row is not None} count={count}\n{subscriber.stdout.read()}"
            raise SystemExit(f"Telemetry persistence/dedupe failed: {detail}")
        received_at = telemetry_row.received_at
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
        latency_ms = (received_at - datetime.fromtimestamp(received_ms / 1000, tz=UTC)).total_seconds() * 1000
        print(
            f"message_identity=cm-sim-000001:101:vitals:9001 rows={count} "
            f"heart_rate={telemetry_row.heart_rate_bpm} spo2={telemetry_row.spo2_percent} "
            f"broker_to_persist_ms={latency_ms:.1f}"
        )

        step(5, "Load real PTB-XL Lead II 10 s/100 Hz mV replay window")
        replay_ecg_id = int(os.getenv("PHASE6_REPLAY_ECG_ID", "3"))
        raw = load_ptbxl_replay_window(replay_ecg_id)
        print(
            f"PTB-XL ecg_id={raw['ecg_id']} file={raw['filename_lr']} "
            f"samples={raw['n_samples']} fs={raw['fs_hz']}Hz duration=10.0s units={raw['units']}"
        )

        step(6, "Run Phase 3 preprocessing, exact feature extraction and frozen wearable inference")
        body = {
            "patient_id": patient["patient_id"],
            "pathway": "B_single_lead",
            "model_id": ALLOWED_MODELS["B_single_lead"],
            "sampling_frequency_hz": raw["fs_hz"],
            "leads": raw["leads"],
            "units": raw["units"],
            "samples_mv": raw["samples_mv"],
            "data_origin": "public_dataset",
            "delivery_mode": "replay",
            "source_ref": {"dataset": "PTB-XL", "version": "1.0.3", "record": raw["filename_lr"]},
        }
        started = time.perf_counter()
        response = client.post("/api/v1/ecg", headers=headers, json=body)
        api_ms = (time.perf_counter() - started) * 1000
        require(response.status_code == 201, "ECG inference failed", response.get_json())
        data = response.get_json()["data"]
        prediction = data["prediction"]
        quality = prediction["input_quality"]
        print(
            f"model={prediction['model_id']} status={prediction['status']} "
            f"score={prediction['score']} threshold={prediction['threshold']} class={prediction['predicted_class']}"
        )
        print(
            f"preprocessing_ms={quality['preprocessing_ms']:.2f} "
            f"feature_extraction_ms={quality['feature_extraction_ms']:.2f} "
            f"model_inference_ms={quality['model_inference_ms']:.2f} "
            f"api_response_ms={api_ms:.2f} acquisition_window_s=10.0"
        )

        step(7, "Retrieve prediction through API")
        pred_id = prediction["prediction_id"]
        retrieved = client.get(f"/api/v1/predictions/{pred_id}", headers=headers)
        require(retrieved.status_code == 200, "prediction retrieval failed", retrieved.get_json())
        print(f"GET /predictions/{pred_id} -> 200")

        step(8, "Generate and retrieve genuine SHAP explanation")
        ex_started = time.perf_counter()
        explanation = client.post(
            f"/api/v1/predictions/{pred_id}/explanations", headers=headers, json={"method": "SHAP"}
        )
        shap_ms = (time.perf_counter() - ex_started) * 1000
        require(explanation.status_code == 201, "SHAP request failed", explanation.get_json())
        ex = explanation.get_json()["data"]
        require(ex["status"] == "completed", "SHAP explanation did not complete", ex)
        fetched = client.get(f"/api/v1/explanations/{ex['explanation_id']}", headers=headers)
        require(fetched.status_code == 200, "explanation retrieval failed", fetched.get_json())
        print(
            f"explanation={ex['explanation_id']} status={ex['status']} "
            f"cache_hit={ex['cache_hit']} shap_api_ms={shap_ms:.2f} "
            f"output_space={ex['output_space']}"
        )

        step(9, "Retrieve clinician dashboard summary")
        dashboard = client.get("/api/v1/dashboard/summary", headers=headers)
        require(dashboard.status_code == 200, "dashboard summary failed", dashboard.get_json())
        print(f"dashboard totals={dashboard.get_json()['data']['totals']}")

        step(10, "Authenticate assigned patient and verify record access")
        patient_login = client.post(
            "/api/v1/auth/login",
            json={"email": "patient@cardiomonitoring.local", "password": password},
        )
        require(patient_login.status_code == 200, "patient login failed", patient_login.get_json())
        patient_headers = {"Authorization": f"Bearer {patient_login.get_json()['data']['access_token']}"}
        own_prediction = client.get(f"/api/v1/predictions/{pred_id}", headers=patient_headers)
        require(own_prediction.status_code == 200, "patient cannot access own prediction", own_prediction.get_json())
        own_explanation = client.get(f"/api/v1/explanations/{ex['explanation_id']}", headers=patient_headers)
        require(
            own_explanation.status_code == 200,
            "patient cannot access own explanation",
            own_explanation.get_json(),
        )
        latest = client.get(f"/api/v1/patients/{patient['patient_id']}/telemetry/latest", headers=patient_headers)
        require(latest.status_code == 200, "patient telemetry retrieval failed", latest.get_json())
        other_id = next(p["patient_id"] for p in patients if p["display_code"] == "CMP-2026-0003")
        denied = client.get(f"/api/v1/patients/{other_id}/summary", headers=patient_headers)
        require(denied.status_code == 403, "cross-patient access was not denied", denied.get_json())
        print("patient own prediction/explanation/telemetry=200 other_patient_summary=403")

        step(11, "Verify persisted relationships")
        with app.app_context():
            from backend.database.models.clinical import ECGRecording, Explanation, Prediction

            prediction_row = db.session.get(Prediction, pred_id)
            recording = db.session.get(ECGRecording, prediction_row.recording_id)
            explanation_row = db.session.get(Explanation, ex["explanation_id"])
            require(prediction_row.patient_id == patient["patient_id"], "prediction patient mismatch")
            require(recording.prediction_id == prediction_row.id, "recording link mismatch")
            require(explanation_row.prediction_id == prediction_row.id, "explanation link mismatch")
            print(
                f"patient={prediction_row.patient_id} recording={recording.id} "
                f"prediction={prediction_row.id} explanation={explanation_row.id}"
            )

        print("\nPHASE 6 DEMO PASSED — research/demo only; not a clinical decision system.")
        return 0
    finally:
        subscriber.terminate()
        try:
            subscriber.wait(timeout=5)
        except subprocess.TimeoutExpired:
            subscriber.kill()


if __name__ == "__main__":
    raise SystemExit(main())
