from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from backend.database.models.enums import AccountStatus, UserRole
from backend.extensions import db


class User(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default=UserRole.clinician, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default=AccountStatus.active, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    patient_profile = relationship(
        "PatientProfile", back_populates="user", uselist=False, foreign_keys="PatientProfile.user_id"
    )
    audit_events = relationship("AuditLog", back_populates="actor", foreign_keys="AuditLog.actor_user_id")

    @property
    def is_active_account(self) -> bool:
        return bool(self.is_active) and self.status == AccountStatus.active

    def touch_login(self) -> None:
        self.last_login_at = utcnow()
