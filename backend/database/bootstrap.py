"""SQLite pragmas and schema bootstrap for local demo."""

from __future__ import annotations

from flask import current_app
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.extensions import db


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def init_db() -> None:
    """Create missing local tables when the database is reachable.

    A failure must not prevent app construction: the health endpoint reports the
    database as down (HTTP 503) without leaking connection details.
    """
    from backend.database import models  # noqa: F401 - register metadata

    try:
        db.create_all()
    except SQLAlchemyError as exc:
        current_app.logger.warning("Database bootstrap deferred: %s", exc.__class__.__name__)
