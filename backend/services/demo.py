"""Deterministic local demonstration seed/reset. Never creates real patient data."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

from backend.database.models.clinical import (
    Alert,
    AuditLog,
    ECGRecording,
    Explanation,
    Notification,
    Prediction,
    SymptomReport,
    TelemetryReading,
    WeightRecord,
)
from backend.database.models.device import Device, DeviceAssignment
from backend.database.models.enums import AlertPriority, AlertStatus, DeviceStatus, DeviceType, UserRole
from backend.database.models.patient import PatientProfile
from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db
from backend.services.security import hash_password


def demo_password() -> str:
    """Never hardcode/print a shared demo credential in tracked source."""
    password = os.getenv("CARDIOMON_DEMO_PASSWORD")
    if not password:
        raise APIError(
            "DEMO_CREDENTIALS_MISSING",
            "Set CARDIOMON_DEMO_PASSWORD in the local environment before seeding demo accounts.",
            400,
        )
    return password


def _dt(hours_ago: int = 0) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours_ago)


def seed_demo(*, reset: bool = False, environment: str = "development") -> dict:
    if environment == "production":
        raise APIError("DEMO_DISABLED", "Demo seeding is disabled in production configuration.", 403)
    password = demo_password()
    if reset:
        for model in [
            Notification,
            Alert,
            Explanation,
            Prediction,
            ECGRecording,
            TelemetryReading,
            WeightRecord,
            SymptomReport,
            DeviceAssignment,
            AuditLog,
        ]:
            db.session.query(model).delete()
        db.session.query(Device).delete()
        db.session.query(PatientProfile).delete()
        db.session.query(User).delete()
        db.session.commit()

    if db.session.scalar(db.select(User).where(User.email == "admin@cardiomonitoring.local")):
        return {"seeded": False, "reason": "demo users already exist"}

    admin = User(
        name="Demo Admin",
        email="admin@cardiomonitoring.local",
        password_hash=hash_password(password),
        role=UserRole.admin,
    )
    clinician = User(
        name="Dr. Nimal Perera",
        email="clinician@cardiomonitoring.local",
        password_hash=hash_password(password),
        role=UserRole.clinician,
    )
    patient_user = User(
        name="Demo Patient",
        email="patient@cardiomonitoring.local",
        password_hash=hash_password(password),
        role=UserRole.patient,
    )
    db.session.add_all([admin, clinician, patient_user])
    db.session.flush()

    p1 = PatientProfile(
        user_id=patient_user.id,
        display_code="CMP-2026-0001",
        given_name="Saman",
        family_name="Silva",
        date_of_birth=date(1972, 4, 10),
        sex="male",
        discharge_date=date(2026, 12, 10),
        primary_clinician_id=clinician.id,
        data_source="test_fixture",
        clinical_notes="Synthetic demo profile. Not a real patient.",
    )
    p2 = PatientProfile(
        display_code="CMP-2026-0002",
        given_name="Kumari",
        family_name="Fernando",
        date_of_birth=date(1968, 9, 2),
        sex="female",
        discharge_date=date(2026, 12, 12),
        primary_clinician_id=clinician.id,
        data_source="test_fixture",
        clinical_notes="Synthetic demo profile. Not a real patient.",
    )
    p3 = PatientProfile(
        display_code="CMP-2026-0003",
        given_name="Ruwan",
        family_name="Jayasinghe",
        date_of_birth=date(1980, 1, 22),
        sex="male",
        discharge_date=date(2026, 12, 15),
        primary_clinician_id=clinician.id,
        data_source="test_fixture",
        clinical_notes="Synthetic demo profile. Not a real patient.",
    )
    db.session.add_all([p1, p2, p3])
    db.session.flush()

    d1 = Device(
        device_id="cm-sim-000001",
        name="Demo Simulator 1",
        device_type=DeviceType.simulator,
        status=DeviceStatus.active,
        is_simulated=True,
        data_source="simulated",
        last_seen_at=_dt(0),
    )
    d2 = Device(
        device_id="cm-sim-000002",
        name="Demo Simulator 2",
        device_type=DeviceType.simulator,
        status=DeviceStatus.active,
        is_simulated=True,
        data_source="simulated",
        last_seen_at=_dt(1),
    )
    d3 = Device(
        device_id="cm-replay-ptbxl",
        name="PTB-XL Replay Source",
        device_type=DeviceType.ptbxl_replay,
        status=DeviceStatus.active,
        is_simulated=False,
        data_source="public_dataset",
        last_seen_at=_dt(2),
    )
    db.session.add_all([d1, d2, d3])
    db.session.flush()

    db.session.add_all(
        [
            DeviceAssignment(
                device_id=d1.id,
                patient_id=p1.id,
                assigned_by_user_id=admin.id,
                starts_at=_dt(48),
            ),
            DeviceAssignment(
                device_id=d2.id,
                patient_id=p2.id,
                assigned_by_user_id=admin.id,
                starts_at=_dt(48),
            ),
            DeviceAssignment(
                device_id=d3.id,
                patient_id=p3.id,
                assigned_by_user_id=admin.id,
                starts_at=_dt(48),
            ),
        ]
    )

    for i in range(6):
        db.session.add(
            TelemetryReading(
                device_id=d1.id,
                patient_id=p1.id,
                measured_at=_dt(i),
                boot_id=1,
                seq=100 + i,
                stream="vitals",
                heart_rate_bpm=78 + i,
                spo2_percent=97.0,
                temperature_c=36.6,
                movement_index=12.0,
                battery_percent=88.0,
                signal_quality="good",
                data_origin="simulated",
                delivery_mode="live",
            )
        )
    db.session.add(
        SymptomReport(
            patient_id=p1.id,
            reported_by_user_id=patient_user.id,
            symptom_code="fatigue",
            severity=2,
            notes="Synthetic demo symptom report.",
            reported_at=_dt(5),
            data_origin="test_fixture",
        )
    )
    db.session.add(
        WeightRecord(
            patient_id=p1.id,
            recorded_by_user_id=patient_user.id,
            weight_kg=72.4,
            measured_at=_dt(24),
            data_origin="manual_entry",
            notes="Synthetic demo measurement",
        )
    )

    alert = Alert(
        patient_id=p1.id,
        device_id=d1.id,
        category="research_demo",
        priority=AlertPriority.medium,
        status=AlertStatus.open,
        title="Demonstration research alert",
        reason="Seeded demonstration scenario only. Not a clinical emergency decision.",
        details={"seeded_demo": True, "label": "DEMONSTRATION ONLY"},
        data_origin="test_fixture",
    )
    db.session.add(alert)
    db.session.flush()
    db.session.add(
        Notification(
            recipient_user_id=clinician.id,
            patient_id=p1.id,
            alert_id=alert.id,
            message="Demo: new research alert for CMP-2026-0001 (synthetic scenario).",
        )
    )
    db.session.add(
        Notification(
            recipient_user_id=patient_user.id,
            patient_id=p1.id,
            alert_id=alert.id,
            message="Demo: your monitoring app has a new research notification (synthetic scenario).",
        )
    )

    db.session.commit()
    return {
        "seeded": True,
        "users": {
            "admin": "admin@cardiomonitoring.local",
            "clinician": "clinician@cardiomonitoring.local",
            "patient": "patient@cardiomonitoring.local",
        },
        "patients": [p1.display_code, p2.display_code, p3.display_code],
        "note": "Credentials are supplied via CARDIOMON_DEMO_PASSWORD and are never printed.",
    }
