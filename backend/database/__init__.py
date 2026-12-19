"""Database layer.

SQLAlchemy instance lives in :mod:`backend.extensions`. Models are imported by
``backend.app`` so Flask-Migrate/Alembic can discover metadata.
"""

from pathlib import Path

from backend.extensions import Base, db

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

__all__ = ["MIGRATIONS_DIR", "Base", "db"]
