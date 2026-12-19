from __future__ import annotations

from datetime import UTC, datetime

from flask import request
from flask_jwt_extended import jwt_required

from backend.database.models.device import Device, DeviceAssignment
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.services.audit import log_audit
from backend.services.auth import current_user
from backend.services.authorization import require_patient_access


def _device_payload(d: Device) -> dict:
    assignment = db.session.scalar(
        db.select(DeviceAssignment)
        .where(DeviceAssignment.device_id == d.id, DeviceAssignment.ends_at.is_(None))
        .order_by(DeviceAssignment.starts_at.desc())
    )
    return {
        "id": d.id,
        "device_id": d.device_id,
        "name": d.name,
        "device_type": d.device_type,
        "status": d.status,
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        "battery_percent": d.battery_percent,
        "is_simulated": d.is_simulated,
        "data_source": d.data_source,
        "assigned_patient_id": assignment.patient_id if assignment else None,
    }


@api_v1.get("/devices")
@jwt_required()
def list_devices():
    user = current_user()
    if user.role not in {"admin", "clinician"}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can list devices.", 403)
    rows = db.session.scalars(db.select(Device).order_by(Device.created_at.desc())).all()
    return api_success({"items": [_device_payload(d) for d in rows]})


@api_v1.post("/devices")
@jwt_required()
def register_device():
    user = current_user()
    if user.role not in {"admin", "clinician"}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can register devices.", 403)
    body = request.get_json(silent=True) or {}
    device_id = (body.get("device_id") or "").strip()
    if not device_id:
        raise APIError("VALIDATION_ERROR", "device_id is required.", 422)
    if db.session.scalar(db.select(Device).where(Device.device_id == device_id)):
        raise APIError("CONFLICT", "Device already exists.", 409)
    d = Device(
        device_id=device_id,
        name=body.get("name"),
        device_type=body.get("device_type", "simulator"),
        firmware_version=body.get("firmware_version"),
        status=body.get("status", "registered"),
        is_simulated=bool(body.get("is_simulated", True)),
        data_source=body.get("data_source", "simulated"),
    )
    db.session.add(d)
    log_audit(action="device.register", resource_type="device", resource_id=d.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(_device_payload(d), status=201)


@api_v1.post("/devices/<device_id>/assign")
@jwt_required()
def assign_device(device_id: str):
    user = current_user()
    if user.role not in {"admin", "clinician"}:
        raise APIError("FORBIDDEN", "Only clinicians/admins can assign devices.", 403)
    d = db.session.scalar(db.select(Device).where(Device.device_id == device_id))
    if d is None:
        d = db.session.get(Device, device_id)
    if d is None:
        raise APIError("RESOURCE_NOT_FOUND", "Device not found.", 404)
    body = request.get_json(silent=True) or {}
    patient_id = body.get("patient_id")
    if not patient_id:
        raise APIError("VALIDATION_ERROR", "patient_id is required.", 422)
    patient = require_patient_access(user, patient_id)
    # end existing assignment
    existing = db.session.scalar(
        db.select(DeviceAssignment).where(DeviceAssignment.device_id == d.id, DeviceAssignment.ends_at.is_(None))
    )
    if existing:
        existing.ends_at = datetime.now(UTC)
    assignment = DeviceAssignment(
        device_id=d.id, patient_id=patient.id, assigned_by_user_id=user.id, starts_at=datetime.now(UTC)
    )
    db.session.add(assignment)
    d.status = "active"
    log_audit(
        action="device.assign",
        resource_type="device",
        resource_id=d.id,
        actor_user_id=user.id,
        details={"patient_id": patient.id},
    )
    db.session.commit()
    return api_success(
        {
            "device": _device_payload(d),
            "assignment_id": assignment.id,
            "patient_id": patient.id,
            "assigned_patient_id": patient.id,
        }
    )
