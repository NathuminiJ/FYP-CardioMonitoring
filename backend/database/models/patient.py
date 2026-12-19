from __future__ import annotations

from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import TimestampMixin, UUIDPrimaryKeyMixin
from backend.database.models.enums import PatientStatus
from backend.extensions import db


class PatientProfile(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "patient_profiles"
    __table_args__ = (UniqueConstraint("display_code", name="uq_patient_display_code"),)

    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    display_code: Mapped[str] = mapped_column(String(32), nullable=False)
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    clinical_notes: Mapped[str | None] = mapped_column(Text)
    discharge_date: Mapped[date | None] = mapped_column(Date)
    monitoring_status: Mapped[str] = mapped_column(String(40), default=PatientStatus.active, nullable=False, index=True)
    primary_clinician_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    data_source: Mapped[str] = mapped_column(String(40), default="manual_entry", nullable=False)

    user = relationship("User", back_populates="patient_profile", foreign_keys=[user_id])
    primary_clinician = relationship("User", foreign_keys=[primary_clinician_id])
    assignments = relationship("DeviceAssignment", back_populates="patient")
