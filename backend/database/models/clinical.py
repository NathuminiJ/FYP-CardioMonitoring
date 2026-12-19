from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from backend.database.models.enums import AlertPriority, AlertStatus, ExplanationStatus, JobStatus, PredictionStatus
from backend.extensions import db


class TelemetryReading(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "telemetry_readings"
    __table_args__ = (UniqueConstraint("device_id", "boot_id", "stream", "seq", name="uq_telemetry_dedupe"),)

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), index=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    boot_id: Mapped[int | None] = mapped_column(Integer)
    seq: Mapped[int | None] = mapped_column(Integer)
    stream: Mapped[str] = mapped_column(String(32), default="vitals", nullable=False)
    heart_rate_bpm: Mapped[float | None] = mapped_column(Float)
    spo2_percent: Mapped[float | None] = mapped_column(Float)
    temperature_c: Mapped[float | None] = mapped_column(Float)
    movement_index: Mapped[float | None] = mapped_column(Float)
    battery_percent: Mapped[float | None] = mapped_column(Float)
    signal_quality: Mapped[str | None] = mapped_column(String(32))
    sensor_availability: Mapped[dict | None] = mapped_column(JSON)
    missing_reasons: Mapped[dict | None] = mapped_column(JSON)
    data_origin: Mapped[str] = mapped_column(String(32), default="simulated", nullable=False)
    delivery_mode: Mapped[str] = mapped_column(String(16), default="live", nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSON)


class ECGRecording(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "ecg_recordings"
    __table_args__ = (UniqueConstraint("device_id", "boot_id", "stream", "seq", name="uq_ecg_dedupe"),)

    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), index=True)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), index=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    sampling_frequency_hz: Mapped[int] = mapped_column(Integer, nullable=False)
    lead_name: Mapped[str] = mapped_column(String(16), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    waveform_json: Mapped[dict] = mapped_column(JSON, nullable=False)  # stores samples/metadata; not logged
    signal_quality: Mapped[str | None] = mapped_column(String(32))
    data_origin: Mapped[str] = mapped_column(String(32), nullable=False)
    delivery_mode: Mapped[str] = mapped_column(String(16), default="replay", nullable=False)
    source_ref: Mapped[dict | None] = mapped_column(JSON)
    processing_status: Mapped[str] = mapped_column(String(32), default="received", nullable=False)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), index=True)
    boot_id: Mapped[int | None] = mapped_column(Integer)
    seq: Mapped[int | None] = mapped_column(Integer)
    stream: Mapped[str] = mapped_column(String(32), default="ecg", nullable=False)

    prediction = relationship("Prediction", foreign_keys=[prediction_id])


class Prediction(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "predictions"

    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), index=True)
    recording_id: Mapped[str | None] = mapped_column(ForeignKey("ecg_recordings.id", ondelete="SET NULL"), index=True)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    pathway: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    predicted_class: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default=PredictionStatus.completed, nullable=False, index=True)
    signal_quality: Mapped[str | None] = mapped_column(String(32))
    input_quality: Mapped[dict | None] = mapped_column(JSON)
    processing_duration_ms: Mapped[float | None] = mapped_column(Float)
    data_origin: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)

    explanations = relationship("Explanation", back_populates="prediction")


class Explanation(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "explanations"

    prediction_id: Mapped[str] = mapped_column(
        ForeignKey("predictions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=ExplanationStatus.pending, nullable=False, index=True)
    payload: Mapped[dict | None] = mapped_column(JSON)
    output_space: Mapped[str | None] = mapped_column(String(120))
    fidelity: Mapped[dict | None] = mapped_column(JSON)
    processing_duration_ms: Mapped[float | None] = mapped_column(Float)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    cache_hit: Mapped[bool | None] = mapped_column(default=False)

    prediction = relationship("Prediction", back_populates="explanations")


class Alert(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "alerts"

    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), index=True)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), index=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default=AlertPriority.medium, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default=AlertStatus.open, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(String(200))
    details: Mapped[dict | None] = mapped_column(JSON)
    data_origin: Mapped[str] = mapped_column(String(32), default="manual_entry", nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_notes: Mapped[str | None] = mapped_column(Text)


class SymptomReport(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "symptom_reports"

    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reported_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    symptom_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(32), default="manual_entry", nullable=False)


class WeightRecord(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "weight_records"

    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recorded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(8), default="kg", nullable=False)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(32), default="manual_entry", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "notifications"

    recipient_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient_profiles.id", ondelete="SET NULL"), index=True)
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"), index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(UUIDPrimaryKeyMixin, db.Model):
    __tablename__ = "audit_logs"

    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), index=True)
    outcome: Mapped[str] = mapped_column(String(32), default="success", nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    actor = relationship("User", back_populates="audit_events", foreign_keys=[actor_user_id])


class Job(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "jobs"

    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.queued, nullable=False, index=True)
    payload: Mapped[dict | None] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
