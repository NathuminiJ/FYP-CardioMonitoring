"""Database layer.

The SQLAlchemy instance lives in :mod:`backend.extensions`. ORM models
(patients, devices, telemetry, predictions, alerts, audit log, ...) are added
in Phase 2 following ``documentation/architecture/api-data-contracts.md``;
schema migrations will be managed with Flask-Migrate in
``backend/database/migrations``.
"""

from pathlib import Path

from backend.extensions import Base, db

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

__all__ = ["MIGRATIONS_DIR", "Base", "db"]
