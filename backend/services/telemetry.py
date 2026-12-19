"""Idempotent C4 telemetry ingestion.

Message identity (documented contract): ``(device_id, boot_id, stream, seq)``
where ``device_id`` is the internal registered-device UUID and ``boot_id`` is the
device boot counter from the payload. Retransmissions are ignored rather than
partially applied.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from backend.database.models.clinical import TelemetryReading
from backend.database.models.device import Device, DeviceAssignment
from backend.database.models.enums import DeviceStatus
from backend.errors import APIError
from backend.extensions import db
from backend.schemas.telemetry import VitalsPayload


def resolve_registered_device(device_id: str) -> Device:
    """Reject unknown/inactive devices; topic and payload IDs must already have been matched."""
    device = db.session.scalar(db.select(Device).where(Device.device_id == device_id))
    if device is None:
        raise APIError("UNKNOWN_DEVICE", "Device is not registered.", 403)
    if device.status not in {DeviceStatus.active, DeviceStatus.registered}:
        raise APIError("DEVICE_INACTIVE", "Device is not active.", 403)
    return device


def current_patient_id(device: Device) -> str:
    """Return the active assignment; unassigned devices cannot produce patient readings."""
    assignment = db.session.scalar(
        db.select(DeviceAssignment)
        .where(DeviceAssignment.device_id == device.id, DeviceAssignment.ends_at.is_(None))
        .order_by(DeviceAssignment.starts_at.desc())
    )
    if assignment is None:
        raise APIError("DEVICE_UNASSIGNED", "Device has no active patient assignment.", 403)
    return assignment.patient_id


def ingest_vitals(payload: VitalsPayload, *, topic_device_id: str, received_at: datetime | None = None) -> dict:
    started = time.perf_counter()
    if topic_device_id != payload.device_id:
        raise APIError("IDENTITY_MISMATCH", "Topic device_id does not match payload device_id.", 403)
    device = resolve_registered_device(payload.device_id)
    patient_id = current_patient_id(device)
    validation_ms = (time.perf_counter() - started) * 1000

    def value_of(measurement):
        # None stays None; 0.0 is preserved as a real reading.
        return measurement.value if measurement else None

    missing = {}
    for name, measurement in (
        ("heart_rate", payload.heart_rate),
        ("pulse_rate", payload.pulse_rate),
        ("spo2", payload.spo2),
        ("skin_temperature", payload.skin_temperature),
    ):
        if measurement is not None and measurement.value is None:
            missing[name] = measurement.missing_reason or "missing"
    if payload.activity and payload.activity.movement_index and payload.activity.movement_index.value is None:
        missing["activity"] = payload.activity.missing_reason or "missing"

    quality = payload.signal_quality or {}
    quality_class = quality.get("class") if isinstance(quality, dict) else None
    if quality_class in {"unusable", "bad"}:
        quality_class = "poor"

    reading = TelemetryReading(
        device_id=device.id,
        patient_id=patient_id,
        measured_at=payload.measured_at(),
        received_at=received_at or datetime.now(UTC),
        boot_id=payload.boot_id,
        seq=payload.seq,
        stream="vitals",
        heart_rate_bpm=value_of(payload.heart_rate),
        spo2_percent=value_of(payload.spo2),
        temperature_c=value_of(payload.skin_temperature),
        movement_index=value_of(payload.activity.movement_index) if payload.activity else None,
        battery_percent=quality.get("battery_percent") if isinstance(quality, dict) else None,
        signal_quality=quality_class,
        sensor_availability={
            "heart_rate": payload.heart_rate is not None and value_of(payload.heart_rate) is not None,
            "spo2": payload.spo2 is not None and value_of(payload.spo2) is not None,
            "skin_temperature": payload.skin_temperature is not None and value_of(payload.skin_temperature) is not None,
            "movement_index": bool(
                payload.activity
                and payload.activity.movement_index
                and value_of(payload.activity.movement_index) is not None
            ),
        },
        missing_reasons=missing or None,
        data_origin=payload.data_origin,
        delivery_mode=payload.delivery_mode,
        payload=payload.model_dump(by_alias=True, mode="json"),
    )

    device.last_seen_at = reading.received_at
    if reading.battery_percent is not None:
        device.battery_percent = reading.battery_percent

    persist_started = time.perf_counter()
    db.session.add(reading)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {
            "duplicate": True,
            "message_identity": f"{device.device_id}:{payload.boot_id}:vitals:{payload.seq}",
            "validation_ms": validation_ms,
            "persistence_ms": (time.perf_counter() - persist_started) * 1000,
        }
    return {
        "duplicate": False,
        "reading_id": reading.id,
        "patient_id": patient_id,
        "message_identity": f"{device.device_id}:{payload.boot_id}:vitals:{payload.seq}",
        "validation_ms": validation_ms,
        "persistence_ms": (time.perf_counter() - persist_started) * 1000,
    }
