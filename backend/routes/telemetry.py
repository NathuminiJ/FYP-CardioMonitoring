"""HTTP mirror of the MQTT telemetry contract for local verification/demo.

MQTT remains the device-originated path; this endpoint exists so the same
validated ingestion service can be exercised deterministically without a broker.
"""

from __future__ import annotations

from flask import request
from flask_jwt_extended import jwt_required

from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.schemas.telemetry import parse_vitals_payload
from backend.services.auth import current_user
from backend.services.telemetry import ingest_vitals


@api_v1.post("/telemetry/vitals")
@jwt_required()
def post_vitals():
    user = current_user()
    if user.role not in {"admin", "clinician"}:
        raise APIError("FORBIDDEN", "Only clinicians/admins may use the HTTP telemetry mirror.", 403)
    body = request.get_json(silent=True) or {}
    payload = parse_vitals_payload(body)
    result = ingest_vitals(payload, topic_device_id=payload.device_id)
    db.session.commit()
    return api_success(result, status=200 if result["duplicate"] else 201)
