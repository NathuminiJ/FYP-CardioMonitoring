"""Controlled enums stored as strings for SQLite portability."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    admin = "admin"
    clinician = "clinician"
    patient = "patient"


class AccountStatus(StrEnum):
    active = "active"
    inactive = "inactive"


class PatientStatus(StrEnum):
    active = "active"
    discharged = "discharged_from_monitoring"
    withdrawn = "withdrawn"


class DeviceType(StrEnum):
    wearable_prototype = "wearable_prototype"
    simulator = "simulator"
    ptbxl_replay = "ptbxl_replay"


class DeviceStatus(StrEnum):
    registered = "registered"
    active = "active"
    inactive = "inactive"
    retired = "retired"


class DataOrigin(StrEnum):
    physical_sensor = "physical_sensor"
    public_dataset = "public_dataset"
    simulated = "simulated"
    manual_entry = "manual_entry"
    test_fixture = "test_fixture"


class DeliveryMode(StrEnum):
    live = "live"
    backfill = "backfill"
    replay = "replay"


class PredictionStatus(StrEnum):
    completed = "completed"
    insufficient_data = "insufficient_data"
    rejected_low_quality = "rejected_low_quality"
    error = "error"


class ExplanationStatus(StrEnum):
    pending = "pending"
    completed = "completed"
    failed = "failed"


class AlertStatus(StrEnum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"
    suppressed = "suppressed"


class AlertPriority(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class JobStatus(StrEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
