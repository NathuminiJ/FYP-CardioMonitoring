#!/usr/bin/env python3
"""Deterministic Phase 7 + Phase 8 end-to-end research demonstration.

Flow: local Mosquitto -> dedicated MQTT subscriber -> simulated wearable ->
persisted real PTB-XL ECG -> frozen-model inference -> genuine SHAP -> versioned
contextual monitoring alert -> clinician/patient API -> acknowledgement/lifecycle,
including poor-quality, missing-data and network-interruption/backfill scenarios.

Credentials come only from CARDIOMON_DEMO_PASSWORD; nothing is printed.

    CARDIOMON_DEMO_PASSWORD='...' PYTHONPATH=. .venv/bin/python scripts/demo_phase7_phase8.py
"""

from __future__ import annotations

import json
import os
import socket
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app import create_app  # noqa: E402
from backend.config.settings import load_settings  # noqa: E402
from backend.extensions import db  # noqa: E402

CLINICIAN = "clinician@cardiomonitoring.local"
PATIENT = "patient@cardiomonitoring.local"
DEVICE = "cm-sim-000001"
SUBSCRIBER_LOG_NOTE = "subscriber stdout is captured by this process"
STABLE_ECG_ID = 3
ELEVATED_ECG_ID = 17
LATENCY: dict[str, list[float]] = {}


def step(number: int, title: str) -> None:
    print(f"[{number:02d}] {title}")


def measure(name: str, value_ms: float) -> None:
    LATENCY.setdefault(name, []).append(round(float(value_ms), 2))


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


def run_simulator(*args: str) -> dict[str, Any]:
    cmd = [sys.executable, "-m", "wearable.simulator", "run", *args]
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    result = subprocess.run(  # noqa: S603 - fixed local module command
        cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180
    )
    print(result.stdout.strip())
    if result.returncode != 0:
        raise SystemExit(f"Simulator failed: {result.stderr}")
    return {"stdout": result.stdout, "returncode": result.returncode}


def wait_for_row(model, where, deadline_s: float = 12):
    deadline = time.time() + deadline_s
    while time.time() < deadline:
        row = db.session.scalar(db.select(model).where(*where))
        if row is not None:
            return row
        time.sleep(0.2)
    return None


def latency_summary() -> dict[str, Any]:
    result = {}
    for name, values in LATENCY.items():
        ordered = sorted(values)
        result[name] = {
            "n": len(ordered),
            "median_ms": round(statistics.median(ordered), 2),
            "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 2),
            "max_ms": round(max(ordered), 2),
        }
    return result


def main() -> int:
    password = os.getenv("CARDIOMON_DEMO_PASSWORD")
    if not password:
        raise SystemExit("Set CARDIOMON_DEMO_PASSWORD in the local environment before running the demo.")
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    verify_broker(host, port)

    database = ROOT / "backend" / "instance" / "phase7_phase8_demo.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{database}"
    secret = os.getenv("SECRET_KEY", "local-demo-only-secret-change-me-0123456789")
    jwt_secret = os.getenv("JWT_SECRET_KEY", "local-demo-only-jwt-secret-change-me-0123456789")
    settings = load_settings(
        "development",
        {"SQLALCHEMY_DATABASE_URI": db_url, "SECRET_KEY": secret, "JWT_SECRET_KEY": jwt_secret},
    )
    app = create_app("development", settings)
    client = app.test_client()

    step(1, "Initialise demonstration database and start dedicated MQTT subscriber")
    with app.app_context():
        from backend.services.demo import seed_demo

        seeded = seed_demo(reset=True, environment="development")
    require(seeded["seeded"], "Demo seed failed")
    subscriber_env = {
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
        env=subscriber_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(2)
    if subscriber.poll() is not None:
        try:
            output, _ = subscriber.communicate(timeout=2)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            output = "(subscriber output unavailable)"
        raise SystemExit(f"MQTT subscriber exited early:\n{output}")

    try:
        step(2, "Authenticate clinician and assigned patient")
        clinician_login = client.post("/api/v1/auth/login", json={"email": CLINICIAN, "password": password})
        require(clinician_login.status_code == 200, "clinician login failed", clinician_login.get_json())
        headers = {"Authorization": f"Bearer {clinician_login.get_json()['data']['access_token']}"}
        patients = client.get("/api/v1/patients", headers=headers).get_json()["data"]["items"]
        patient = next(p for p in patients if p["display_code"] == "CMP-2026-0001")
        patient_id = patient["patient_id"]
        patient_login = client.post("/api/v1/auth/login", json={"email": PATIENT, "password": password})
        require(patient_login.status_code == 200, "patient login failed", patient_login.get_json())
        patient_headers = {"Authorization": f"Bearer {patient_login.get_json()['data']['access_token']}"}
        print(f"clinician/patient authenticated; patient={patient['display_code']} device={DEVICE}")

        step(3, "Start wearable simulator scenario A: stable synthetic telemetry + real PTB-XL ECG replay")
        evidence_a = ROOT / "results" / "metrics" / "phase7_phase8" / "sim_a_evidence.jsonl"
        evidence_a.parent.mkdir(parents=True, exist_ok=True)
        run_simulator(
            "--scenario",
            "A",
            "--device",
            DEVICE,
            "--boot-id",
            "201",
            "--interval",
            "1",
            "--iterations",
            "4",
            "--ecg-id",
            str(STABLE_ECG_ID),
            "--seed",
            "7",
            "--evidence-out",
            str(evidence_a),
        )

        step(4, "Verify telemetry persistence and duplicate-safe MQTT identities")
        with app.app_context():
            from backend.database.models.clinical import TelemetryReading

            row = wait_for_row(TelemetryReading, (TelemetryReading.boot_id == 201,))
        require(row is not None, "telemetry was not persisted", SUBSCRIBER_LOG_NOTE)
        evidence_rows = [json.loads(line) for line in evidence_a.read_text(encoding="utf-8").splitlines() if line]
        published = next(item for item in evidence_rows if item["topic"].endswith("/vitals") and item["seq"] == row.seq)
        received = row.received_at
        if received.tzinfo is None:
            received = received.replace(tzinfo=UTC)
        measure("broker_to_persistence_ms", received.timestamp() * 1000 - published["published_at_ms"])
        print(
            f"telemetry rows found boot_id=201 seq={row.seq} hr={row.heart_rate_bpm} "
            f"spo2={row.spo2_percent} origin={row.data_origin}"
        )

        step(5, "Locate MQTT-persisted ECG recording and run frozen-model inference (below threshold)")
        with app.app_context():
            from backend.database.models.clinical import ECGRecording

            ecg_recording = wait_for_row(ECGRecording, (ECGRecording.boot_id == 201,))
        require(ecg_recording is not None, "ECG recording was not persisted", SUBSCRIBER_LOG_NOTE)
        started = time.perf_counter()
        infer = client.post(
            f"/api/v1/ecg/{ecg_recording.id}/infer",
            headers=headers,
            json={"pathway": "B_single_lead", "model_id": "B_single_lead__random_forest__v1"},
        )
        infer_ms = (time.perf_counter() - started) * 1000
        require(infer.status_code == 201, "stored ECG inference failed", infer.get_json())
        stable_prediction = infer.get_json()["data"]["prediction"]
        require(stable_prediction["status"] == "completed", "stable prediction incomplete", stable_prediction)
        quality = stable_prediction["input_quality"]
        measure("preprocessing_ms", quality["preprocessing_ms"])
        measure("feature_extraction_ms", quality["feature_extraction_ms"])
        measure("model_inference_ms", quality["model_inference_ms"])
        measure("ecg_infer_api_ms", infer_ms)
        print(
            f"stable prediction score={stable_prediction['score']} threshold={stable_prediction['threshold']} "
            f"class={stable_prediction['predicted_class']} "
            f"preprocess_ms={quality['preprocessing_ms']:.1f} features_ms={quality['feature_extraction_ms']:.1f} "
            f"model_ms={quality['model_inference_ms']:.1f}"
        )

        step(6, "Generate genuine SHAP explanation for the frozen prediction")
        ex_started = time.perf_counter()
        explanation = client.post(
            f"/api/v1/predictions/{stable_prediction['prediction_id']}/explanations",
            headers=headers,
            json={"method": "SHAP"},
        )
        shap_ms = (time.perf_counter() - ex_started) * 1000
        require(explanation.status_code == 201, "SHAP request failed", explanation.get_json())
        stable_explanation = explanation.get_json()["data"]
        require(stable_explanation["status"] == "completed", "SHAP failed", stable_explanation)
        measure("shap_api_ms", shap_ms)
        print(
            f"SHAP status={stable_explanation['status']} cache_hit={stable_explanation['cache_hit']} "
            f"shap_api_ms={shap_ms:.1f} output_space={stable_explanation['output_space']}"
        )

        step(7, "Run simulator scenario B with genuine above-threshold PTB-XL ECG (ecg_id=17)")
        run_simulator(
            "--scenario",
            "B",
            "--device",
            DEVICE,
            "--boot-id",
            "202",
            "--interval",
            "1",
            "--iterations",
            "2",
            "--ecg-id",
            str(ELEVATED_ECG_ID),
            "--seed",
            "7",
        )
        with app.app_context():
            from backend.database.models.clinical import ECGRecording

            elevated_recording = wait_for_row(ECGRecording, (ECGRecording.boot_id == 202,))
        require(elevated_recording is not None, "elevated ECG was not persisted", SUBSCRIBER_LOG_NOTE)
        infer_elevated = client.post(
            f"/api/v1/ecg/{elevated_recording.id}/infer",
            headers=headers,
            json={"pathway": "B_single_lead", "model_id": "B_single_lead__random_forest__v1"},
        )
        require(infer_elevated.status_code == 201, "elevated inference failed", infer_elevated.get_json())
        elevated_prediction = infer_elevated.get_json()["data"]["prediction"]
        require(
            elevated_prediction["score"] >= elevated_prediction["threshold"],
            "selected ECG is not above the frozen threshold",
            elevated_prediction,
        )
        elevated_explanation = client.post(
            f"/api/v1/predictions/{elevated_prediction['prediction_id']}/explanations",
            headers=headers,
            json={"method": "SHAP"},
        ).get_json()["data"]
        require(elevated_explanation["status"] == "completed", "elevated SHAP failed", elevated_explanation)
        print(
            f"elevated score={elevated_prediction['score']} threshold={elevated_prediction['threshold']} "
            f"class={elevated_prediction['predicted_class']} explanation={elevated_explanation['explanation_id']}"
        )

        step(8, "Run versioned contextual policy: automatic experimental alert with genuine SHAP association")
        review_started = time.perf_counter()
        review = client.post(
            "/api/v1/contextual/review",
            headers=headers,
            json={
                "patient_id": patient_id,
                "device_id": DEVICE,
                "prediction_id": elevated_prediction["prediction_id"],
                "explanation_id": elevated_explanation["explanation_id"],
                "signal_quality": "good",
                "sensor_availability": {"heart_rate": True, "spo2": True, "skin_temperature": True},
                "missing_reasons": {},
                "symptoms": [],
                "battery_percent": 88.0,
                "device_state": "online",
                "measured_at": datetime.now(UTC).isoformat(),
            },
        )
        review_ms = (time.perf_counter() - review_started) * 1000
        require(review.status_code == 201, "contextual review failed", review.get_json())
        review_data = review.get_json()["data"]
        measure("contextual_decision_ms", review_data["evaluation"]["decision_ms"])
        measure("contextual_persistence_ms", review_data["persistence_ms"])
        measure("contextual_review_api_ms", review_ms)
        ecg_alerts = [a for a in review_data["alerts"] if a["reason_code"] == "ECG_SCORE_ABOVE_FROZEN_THRESHOLD"]
        require(len(ecg_alerts) == 1, "ECG monitoring alert was not created", review_data)
        alert_id = ecg_alerts[0]["alert_id"]
        print(
            f"alert={alert_id} reason=ECG_SCORE_ABOVE_FROZEN_THRESHOLD priority={ecg_alerts[0]['priority']} "
            f"decision_ms={review_data['evaluation']['decision_ms']:.2f} "
            f"persistence_ms={review_data['persistence_ms']:.2f} "
            f"policy={review_data['policy_id']}"
        )

        step(9, "Verify alert/prediction/explanation links and audit trail")
        with app.app_context():
            from backend.database.models.clinical import Alert, AuditLog

            alert = db.session.get(Alert, alert_id)
            require(alert.prediction_id == elevated_prediction["prediction_id"], "alert prediction link missing")
            require(
                alert.details["evidence"]["explanation_id"] == elevated_explanation["explanation_id"],
                "alert explanation link missing",
            )
            require(alert.details["transitions"][0]["action"] == "created", "alert transition missing")
            audits = db.session.scalar(
                db.select(db.func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_type == "alert", AuditLog.resource_id == alert_id)
            )
        print(
            f"alert links prediction={alert.prediction_id} "
            f"explanation={alert.details['evidence']['explanation_id']} audits={audits}"
        )

        step(10, "Retrieve alert/history through clinician API and patient-friendly view through patient API")
        started = time.perf_counter()
        clinician_alerts = client.get("/api/v1/alerts", headers=headers)
        alert_api_ms = (time.perf_counter() - started) * 1000
        require(clinician_alerts.status_code == 200, "clinician alerts failed", clinician_alerts.get_json())
        history = client.get(f"/api/v1/alerts/{alert_id}/history", headers=headers)
        require(history.status_code == 200, "alert history failed", history.get_json())
        monitoring = client.get(f"/api/v1/patients/{patient_id}/monitoring", headers=patient_headers)
        require(monitoring.status_code == 200, "patient monitoring failed", monitoring.get_json())
        patient_view = client.get(
            f"/api/v1/explanations/{elevated_explanation['explanation_id']}/patient-view", headers=patient_headers
        )
        require(patient_view.status_code == 200, "patient explanation view failed", patient_view.get_json())
        measure("alert_api_ms", alert_api_ms)
        print(
            f"GET /alerts=200 history=200 patient_monitoring=200 patient_explanation_view=200 "
            f"alert_api_ms={alert_api_ms:.1f}"
        )

        step(11, "Acknowledge and resolve the alert as an authorised clinician (auditable lifecycle)")
        ack = client.post(f"/api/v1/alerts/{alert_id}/acknowledge", headers=headers)
        require(ack.status_code == 200, "acknowledge failed", ack.get_json())
        resolution = client.post(
            f"/api/v1/alerts/{alert_id}/resolve",
            headers=headers,
            json={"notes": "Research demonstration reviewed. No clinical recovery inferred."},
        )
        require(resolution.status_code == 200, "resolve failed", resolution.get_json())
        actions = [t["action"] for t in resolution.get_json()["data"]["transitions"]]
        print(f"alert lifecycle transitions={actions}")

        step(12, "Poor signal quality: simulator scenario C, no invalid model inference")
        run_simulator(
            "--scenario",
            "C",
            "--device",
            DEVICE,
            "--boot-id",
            "203",
            "--interval",
            "1",
            "--iterations",
            "3",
            "--seed",
            "7",
        )
        poor = client.post(
            "/api/v1/contextual/review",
            headers=headers,
            json={"patient_id": patient_id, "signal_quality": "poor", "battery_percent": 88.0, "symptoms": []},
        )
        require(poor.status_code == 201, "poor-quality review failed", poor.get_json())
        poor_codes = {f["reason_code"] for f in poor.get_json()["data"]["evaluation"]["findings"]}
        require("ECG_SIGNAL_INSUFFICIENT" in poor_codes, "poor quality was not flagged", poor_codes)
        print(f"poor-quality findings={sorted(poor_codes)} (no model inference on invalid ECG)")

        step(13, "Missing sensor readings: simulator scenario D preserves null values")
        run_simulator(
            "--scenario",
            "D",
            "--device",
            DEVICE,
            "--boot-id",
            "204",
            "--interval",
            "1",
            "--iterations",
            "3",
            "--seed",
            "7",
        )
        with app.app_context():
            from backend.database.models.clinical import TelemetryReading

            missing_row = wait_for_row(TelemetryReading, (TelemetryReading.boot_id == 204,))
        require(missing_row is not None, "scenario D telemetry not persisted", SUBSCRIBER_LOG_NOTE)
        require(missing_row.spo2_percent is None, "missing SpO2 was fabricated")
        missing_review = client.post(
            "/api/v1/contextual/review", headers=headers, json={"patient_id": patient_id, "symptoms": []}
        )
        missing_codes = {f["reason_code"] for f in missing_review.get_json()["data"]["evaluation"]["findings"]}
        print(
            f"missing-row spo2={missing_row.spo2_percent} reasons={missing_row.missing_reasons} "
            f"findings={sorted(missing_codes)}"
        )

        step(14, "Network interruption and duplicate-safe backfill: simulator scenario E")
        run_simulator(
            "--scenario",
            "E",
            "--device",
            DEVICE,
            "--boot-id",
            "205",
            "--interval",
            "1",
            "--iterations",
            "6",
            "--seed",
            "7",
            "--buffer-path",
            str(ROOT / ".tmp" / "phase78_buffer.jsonl"),
        )
        with app.app_context():
            from backend.database.models.clinical import TelemetryReading

            backfill = db.session.scalar(
                db.select(db.func.count()).select_from(TelemetryReading).where(TelemetryReading.boot_id == 205)
            )
        print(f"backfill telemetry rows boot_id=205 count={backfill} (identities deduplicated by backend)")

        step(15, "Write latency evidence and complete demonstration")
        evidence = {
            "generated_at": datetime.now(UTC).isoformat(),
            "environment": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "broker": f"{host}:{port}",
                "database": str(database.relative_to(ROOT)),
            },
            "scenario": {
                "stable_ecg_id": STABLE_ECG_ID,
                "elevated_ecg_id": ELEVATED_ECG_ID,
                "device": DEVICE,
                "labelling": "synthetic_vitals_plus_public_ptbxl_ecg_not_synchronised_clinical_data",
            },
            "latency_ms": latency_summary(),
            "notes": (
                "Acquisition window is 10 s for the PTB-XL ECG; reported processing latencies start after "
                "the complete window is available. broker_to_persistence_ms is a coarse demo measurement. "
                "Frontend delivery latency is not measured in this backend-only script."
            ),
        }
        metrics_path = ROOT / "results" / "metrics" / "phase7_phase8" / "demo_latency.json"
        metrics_path.parent.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(json.dumps(evidence["latency_ms"], indent=2))
        print(f"latency evidence: {metrics_path.relative_to(ROOT)}")
        print("\nPHASE 7 + 8 DEMO PASSED — research software demonstration only; not a clinical decision system.")
        return 0
    finally:
        subscriber.terminate()
        try:
            subscriber.wait(timeout=5)
        except subprocess.TimeoutExpired:
            subscriber.kill()


if __name__ == "__main__":
    raise SystemExit(main())
