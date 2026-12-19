#!/usr/bin/env python3
"""Live demonstration scenarios driven through the real running services.

Every step uses the actual stack: the wearable simulator publishes to Mosquitto,
the MQTT subscriber persists telemetry/ECG, and this script calls the Flask REST
API (port 5001) as the clinician to run frozen-model inference, SHAP and the
versioned contextual monitoring review. Nothing is computed or invented here.

    PYTHONPATH=. .venv/bin/python scripts/demo_scenario.py stable|elevated|poor-signal|disconnect|restore

The demo password is read from CARDIOMON_DEMO_PASSWORD (root .env) and never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API = os.getenv("CARDIOMON_API_BASE_URL", "http://127.0.0.1:5001/api/v1").rstrip("/")
CLINICIAN = "clinician@cardiomonitoring.local"
DEVICE = os.getenv("DEMO_DEVICE_ID", "cm-sim-000001")
PATIENT_CODE = os.getenv("DEMO_PATIENT_CODE", "CMP-2026-0001")
MODEL_ID = "B_single_lead__random_forest__v1"
STABLE_ECG_ID = 3
ELEVATED_ECG_ID = 17


def call(
    method: str, path: str, token: str | None = None, body: dict[str, Any] | None = None, timeout: float = 60
) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method)  # noqa: S310 - fixed local API URL
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode(errors="replace")
        raise SystemExit(f"API {method} {path} failed with HTTP {exc.code}: {payload[:400]}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Flask API unreachable at {API}: {exc.reason}. Run ./scripts/demo_control.sh start") from exc


def data_of(envelope: dict[str, Any]) -> Any:
    return envelope.get("data", envelope)


def login() -> str:
    password = os.getenv("CARDIOMON_DEMO_PASSWORD")
    if not password:
        raise SystemExit("CARDIOMON_DEMO_PASSWORD is not set (load the root .env first).")
    out = data_of(call("POST", "/auth/login", body={"email": CLINICIAN, "password": password}))
    return out["access_token"]


def find_patient(token: str) -> dict[str, Any]:
    items = data_of(call("GET", "/patients?per_page=100", token)).get("items", [])
    for p in items:
        if p.get("display_code") == PATIENT_CODE:
            return p
    raise SystemExit(f"Demo patient {PATIENT_CODE} not found. Run ./scripts/demo_control.sh seed")


def boot_id() -> int:
    # Unique per run so the subscriber's (device, boot_id, stream, seq) idempotency key never collides.
    return int(time.time()) % 2_000_000_000


def simulate(scenario: str, iterations: int, ecg_id: int = STABLE_ECG_ID) -> None:
    cmd = [
        sys.executable,
        "-m",
        "wearable.simulator",
        "run",
        "--scenario",
        scenario,
        "--device",
        DEVICE,
        "--boot-id",
        str(boot_id()),
        "--interval",
        "1",
        "--iterations",
        str(iterations),
        "--ecg-id",
        str(ecg_id),
        "--seed",
        "7",
    ]
    print(f"→ wearable simulator scenario {scenario} ({iterations} messages, device {DEVICE})")
    result = subprocess.run(  # noqa: S603 - fixed argv built from local constants
        cmd, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True, timeout=180
    )
    if result.returncode != 0:
        raise SystemExit(f"Simulator failed:\n{result.stderr[-1500:]}")
    published = sum(1 for line in result.stdout.splitlines() if line.startswith("[publish] ok=True"))
    print(f"  published {published} MQTT messages")


def wait_for_new_ecg(token: str, patient_id: str, known: set[str], timeout: float = 20) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        items = data_of(call("GET", f"/patients/{patient_id}/ecg", token)).get("items", [])
        fresh = [r for r in items if r["recording_id"] not in known]
        if fresh:
            return fresh[0]
        time.sleep(1)
    raise SystemExit("No new ECG recording persisted. Is the MQTT subscriber running? (./scripts/status.sh)")


def existing_ecg_ids(token: str, patient_id: str) -> set[str]:
    return {r["recording_id"] for r in data_of(call("GET", f"/patients/{patient_id}/ecg", token)).get("items", [])}


def analyse(token: str, patient_id: str, recording: dict[str, Any]) -> None:
    print(
        f"→ ECG recording {recording['recording_id']} ({recording.get('source_ref') or recording.get('data_origin')})"
    )
    pred = data_of(
        call(
            "POST", f"/ecg/{recording['recording_id']}/infer", token, {"pathway": "B_single_lead", "model_id": MODEL_ID}
        )
    )
    pred = pred.get("prediction", pred)
    above = "ABOVE" if pred.get("predicted_class") == 1 else "below"
    print(
        f"  frozen model {pred.get('model_id')}: calibrated score {pred.get('score'):.4f} "
        f"vs threshold {pred.get('threshold'):.6f} → {above} threshold (experimental, not a diagnosis)"
    )
    exp = data_of(
        call("POST", f"/predictions/{pred['prediction_id']}/explanations", token, {"method": "SHAP"}, timeout=120)
    )
    exp_id = exp.get("explanation_id")
    print(f"  SHAP explanation {exp_id} status={exp.get('status')}")
    review(token, patient_id, pred["prediction_id"], exp_id)


def review(token: str, patient_id: str, prediction_id: str | None = None, explanation_id: str | None = None) -> None:
    body: dict[str, Any] = {"patient_id": patient_id}
    if prediction_id:
        body.update(prediction_id=prediction_id, explanation_id=explanation_id)
    out = data_of(call("POST", "/contextual/review", token, body))
    alerts = out.get("alerts") or []
    print(f"  contextual review: {len(alerts)} alert(s) raised/updated")
    for a in alerts:
        print(f"    - [{a.get('priority')}] {a.get('reason_code')} ({a.get('action')}, repeat {a.get('repeat_count')})")
    if out.get("note"):
        print(f"  note: {out['note']}")


def publish_offline() -> None:
    import paho.mqtt.publish as publish

    from wearable.simulator.payloads import status_payload, status_topic

    payload = status_payload(device_id=DEVICE, boot_id=boot_id(), seq=1, state="offline", reason="demo_disconnect")
    publish.single(
        status_topic(DEVICE),
        json.dumps(payload),
        qos=1,
        retain=True,
        hostname=os.getenv("MQTT_HOST", "127.0.0.1"),
        port=int(os.getenv("MQTT_PORT", "1883")),
    )
    print(f"→ published retained offline status for {DEVICE}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenario", choices=["stable", "elevated", "poor-signal", "disconnect", "restore"])
    args = parser.parse_args()

    token = login()
    patient = find_patient(token)
    pid = patient["patient_id"]
    print(f"Patient {patient['display_code']} · device {DEVICE} · API {API}")

    if args.scenario in {"stable", "elevated"}:
        ecg_id = STABLE_ECG_ID if args.scenario == "stable" else ELEVATED_ECG_ID
        known = existing_ecg_ids(token, pid)
        simulate("A" if args.scenario == "stable" else "B", 6, ecg_id)
        analyse(token, pid, wait_for_new_ecg(token, pid, known))
    elif args.scenario == "poor-signal":
        simulate("C", 5)
        time.sleep(1.5)
        review(token, pid)
    elif args.scenario == "disconnect":
        publish_offline()
        time.sleep(1.5)
        review(token, pid)
    elif args.scenario == "restore":
        simulate("A", 6, STABLE_ECG_ID)
        time.sleep(1.5)
        review(token, pid)
    print("Done. Refresh Cardio Track / Heart Guard (both poll the API automatically).")


if __name__ == "__main__":
    main()
