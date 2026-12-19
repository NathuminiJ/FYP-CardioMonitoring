from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import TimestampMixin, UUIDPrimaryKeyMixin
from backend.database.models.enums import DeviceStatus, DeviceType
from backend.extensions import db


class Device(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("device_id", name="uq_device_device_id"),)

    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(120))
    device_type: Mapped[str] = mapped_column(String(32), default=DeviceType.simulator, nullable=False, index=True)
    firmware_version: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), default=DeviceStatus.registered, nullable=False, index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    battery_percent: Mapped[float | None] = mapped_column(Float)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    data_source: Mapped[str] = mapped_column(String(40), default="simulated", nullable=False)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    assignments = relationship("DeviceAssignment", back_populates="device")


class DeviceAssignment(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "device_assignments"

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False)
    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assigned_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    notes: Mapped[str | None] = mapped_column(String(255))

    device = relationship("Device", back_populates="assignments")
    patient = relationship("PatientProfile", back_populates="assignments")
