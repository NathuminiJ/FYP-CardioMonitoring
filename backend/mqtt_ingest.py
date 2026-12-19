"""Dedicated MQTT subscriber for Phase 6 device ingestion.

Run as its own process (never from the Flask reloader):

    PYTHONPATH=. .venv/bin/python -m backend.mqtt_ingest

Callbacks only validate JSON and enqueue immutable work; all DB writes and ECG
processing happen in a single worker thread with its own Flask app context.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import signal
import socket
import sys
import threading
import time
from datetime import UTC, datetime

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from backend.app import create_app
from backend.database.models.clinical import ECGRecording
from backend.database.models.device import Device, DeviceAssignment
from backend.database.models.enums import DataOrigin, DeliveryMode
from backend.errors import APIError
from backend.schemas.telemetry import VitalsPayload
from backend.services.telemetry import ingest_vitals

log = logging.getLogger("cardiomon.mqtt")
TOPIC_RE = re.compile(r"^cardiomon/v1/devices/([^/]+)/(vitals|heartbeat|status|ecg|backfill/(?:vitals|ecg))$")
DEVICE_ID_RE = re.compile(r"^cm-(?:esp32|sim)-[0-9a-f]{6}$")
SUBSCRIBE_TOPICS = [
    "cardiomon/v1/devices/+/vitals",
    "cardiomon/v1/devices/+/heartbeat",
    "cardiomon/v1/devices/+/status",
    "cardiomon/v1/devices/+/ecg",
    "cardiomon/v1/devices/+/backfill/+",
]


class Subscriber:
    def __init__(self, *, host: str, port: int, queue_size: int = 256):
        # None lets load_settings read the project .env (APP_ENV, DATABASE_URL) like the API server.
        self.app = create_app(os.getenv("FLASK_ENV") or None)
        self.work: queue.Queue = queue.Queue(maxsize=queue_size)
        self.stop = threading.Event()
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=os.getenv("MQTT_CLIENT_ID") or f"cardiomon-backend-{socket.gethostname()}",
            clean_session=False,
        )
        self.host = host
        self.port = port
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect

    def _on_connect(self, _client, _userdata, _flags, reason_code, _properties=None):
        if int(getattr(reason_code, "value", reason_code)) != 0:
            log.error("MQTT connect failed reason=%s", reason_code)
            return
        for topic in SUBSCRIBE_TOPICS:
            self.client.subscribe(topic, qos=1)
        log.info("MQTT connected; subscribed to %d topic filters", len(SUBSCRIBE_TOPICS))

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties=None):
        value = int(getattr(reason_code, "value", reason_code))
        if not self.stop.is_set() and value != 0:
            log.warning("MQTT disconnected reason=%s; reconnect loop continues", reason_code)

    def _on_message(self, _client, _userdata, message):
        received_ms = int(time.time() * 1000)
        match = TOPIC_RE.match(message.topic)
        if not match:
            log.warning("unexpected topic=%s", message.topic)
            return
        topic_device_id, stream = match.groups()
        if not DEVICE_ID_RE.match(topic_device_id):
            log.warning("invalid device id in topic=%s", message.topic)
            return
        try:
            body = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            log.warning("invalid JSON topic=%s error=%s", message.topic, exc)
            return
        if not isinstance(body, dict):
            log.warning("payload is not an object topic=%s", message.topic)
            return
        if body.get("device_id") != topic_device_id:
            log.warning(
                "identity mismatch topic_device=%s payload_device=%s",
                topic_device_id,
                body.get("device_id"),
            )
            return
        try:
            self.work.put_nowait((message.topic, stream, body, received_ms))
        except queue.Full:
            log.error("ingestion queue full; dropping topic=%s seq=%s", message.topic, body.get("seq"))

    def _persist_ecg(self, topic: str, body: dict, received_ms: int) -> None:
        """Persist raw ECG packets. AI inference is explicit via the API, never in the callback/worker."""
        with self.app.app_context():
            from backend.extensions import db

            device = db.session.scalar(db.select(Device).where(Device.device_id == body["device_id"]))
            if device is None or device.status not in {"active", "registered"}:
                log.warning("rejected ECG from unregistered device=%s", body["device_id"])
                return
            identity = (device.id, int(body["boot_id"]), "ecg", int(body["seq"]))
            if db.session.scalar(
                db.select(ECGRecording.id).where(
                    ECGRecording.device_id == device.id,
                    ECGRecording.boot_id == identity[1],
                    ECGRecording.stream == "ecg",
                    ECGRecording.seq == identity[3],
                )
            ):
                log.info("duplicate ECG ignored identity=%s", identity)
                return
            samples = body.get("samples") or []
            fs = int(body.get("fs_hz", 0))
            if fs not in {100, 125, 200, 250, 500} or not samples or len(samples) != int(body.get("n_samples", -1)):
                log.warning("invalid ECG packet fs=%s samples=%s", fs, len(samples))
                return
            if str(body.get("unit")) not in {"mV", "mv", "adc_counts"}:
                log.warning("unsupported ECG unit=%s", body.get("unit"))
                return
            assignment = db.session.scalar(
                db.select(DeviceAssignment).where(
                    DeviceAssignment.device_id == device.id,
                    DeviceAssignment.ends_at.is_(None),
                )
            )
            if assignment is None:
                log.warning("rejected ECG from unassigned device=%s", body["device_id"])
                return
            waveform = {
                "samples": samples,
                "unit": body.get("unit"),
                "units": body.get("units"),
                "leads": body.get("leads"),
                "primary_lead": body.get("primary_lead", body.get("lead", "II")),
                "quality": body.get("quality"),
                "schema": body.get("schema"),
            }
            rec = ECGRecording(
                device_id=device.id,
                patient_id=assignment.patient_id,
                measured_at=datetime.fromtimestamp(int(body["t0_ms"]) / 1000, tz=UTC)
                if body.get("t0_ms") is not None
                else datetime.fromtimestamp(received_ms / 1000, tz=UTC),
                sampling_frequency_hz=fs,
                lead_name=str(body.get("primary_lead") or body.get("lead") or "II"),
                sample_count=len(samples),
                waveform_json=waveform,
                signal_quality=(body.get("quality") or {}).get("class", "unknown"),
                data_origin=body.get("data_origin", DataOrigin.physical_sensor),
                delivery_mode="backfill" if "backfill" in topic else body.get("delivery_mode", DeliveryMode.live),
                source_ref={
                    # Keep the dataset provenance (e.g. PTB-XL ecg_id) supplied by the device/replay.
                    **{
                        k: v
                        for k, v in (body.get("source_ref") or {}).items()
                        if k in {"ecg_id", "filename_lr"} and isinstance(v, (int, str))
                    },
                    "topic": topic,
                    "message_id": ":".join(str(v) for v in identity),
                },
                processing_status="received",
                boot_id=body["boot_id"],
                seq=body["seq"],
                stream="ecg",
            )
            db.session.add(rec)
            device.last_seen_at = datetime.now(UTC)
            db.session.commit()
            log.info("ECG packet persisted id=%s identity=%s", rec.id, identity)

    def _handle(self, topic: str, stream: str, body: dict, received_ms: int) -> None:
        try:
            with self.app.app_context():
                from backend.extensions import db

                device = db.session.scalar(db.select(Device).where(Device.device_id == body["device_id"]))
                # An offline ("inactive") registered device must still be able to report that it is back online.
                reconnecting = device is not None and device.status == "inactive" and stream == "status"
                if device is None or (device.status not in {"active", "registered"} and not reconnecting):
                    log.warning("rejected message from unregistered device=%s", body["device_id"])
                    return
                if stream == "vitals":
                    payload = VitalsPayload.model_validate(body)
                    result = ingest_vitals(
                        payload,
                        topic_device_id=body["device_id"],
                        received_at=datetime.fromtimestamp(received_ms / 1000, tz=UTC),
                    )
                    log.info(
                        "vitals ingested identity=%s duplicate=%s persistence_ms=%.2f",
                        result["message_identity"],
                        result["duplicate"],
                        result["persistence_ms"],
                    )
                elif stream in {"heartbeat", "status"}:
                    device.last_seen_at = datetime.now(UTC)
                    if stream == "status" and body.get("state"):
                        device.status = "active" if body["state"] == "online" else "inactive"
                    db.session.commit()
                elif stream in {"ecg", "backfill/ecg"}:
                    self._persist_ecg(topic, body, received_ms)
        except (ValidationError, APIError, KeyError, TypeError, ValueError) as exc:
            db.session.rollback()
            log.warning("invalid message rejected topic=%s error=%s", topic, exc)
        except Exception as exc:  # noqa: BLE001 - worker must survive a bad message
            db.session.rollback()
            log.exception("ingestion failure topic=%s error=%s", topic, exc)

    def _worker(self):
        while not self.stop.is_set():
            try:
                item = self.work.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                self._handle(*item)
            finally:
                self.work.task_done()

    def run(self):
        worker = threading.Thread(target=self._worker, name="mqtt-ingest-worker", daemon=True)
        worker.start()

        def shutdown(_signum, _frame):
            log.info("shutdown requested")
            self.stop.set()

        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.connect_async(self.host, self.port, keepalive=60)
        self.client.loop_start()
        log.info("MQTT subscriber started broker=%s:%s queue=%s", self.host, self.port, self.work.maxsize)
        while not self.stop.is_set():
            time.sleep(0.25)
        self.client.loop_stop()
        self.client.disconnect()
        self.work.join()
        log.info("MQTT subscriber stopped")


def main() -> int:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    Subscriber(host=host, port=port).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
