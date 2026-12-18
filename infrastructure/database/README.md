# Database notes

The decision record is [TDR-006](../../documentation/architecture/technical-decision-records.md#tdr-006-sqlite-for-development-behind-sqlalchemy): SQLite for development, accessed through SQLAlchemy.

| Database | Location | Contents in Phase 1 |
|---|---|---|
| Backend (system of record) | `backend/instance/cardiomonitoring_dev.db` (git-ignored), set by `DATABASE_URL` in `.env` | **No domain tables yet.** The health check runs `SELECT 1` to confirm connectivity. |
| Backend tests | In memory (`sqlite:///:memory:`, `testing` profile) | Created and discarded by each test run |
| Cardio Track | `cardio-track/database/database.sqlite` (git-ignored) | Laravel framework tables only (sessions, cache, queue jobs). Never physiological data. |

A relative SQLite path in `DATABASE_URL` is resolved against the repository root, so the backend uses the same file whatever the working directory (`backend/config/settings.py`, `resolve_database_url`).

## Planned

- **Phase 2.** Domain tables (patients, devices, telemetry and later alerts and audit records) are created through Flask-Migrate (Alembic) migrations kept under version control. The code uses only portable SQLAlchemy constructs.
- **Phase 3.** High-rate ECG ingestion will be batched and load-tested. If SQLite's single-writer limit proves insufficient, PostgreSQL will be adopted through a new technical decision record.

## Rules

- Database files are never committed.
- No real patient data is stored before ethics approval. Before any identifiable data is stored on this Mac, full-disk encryption must be enabled (see [PROJECT_STATUS.md](../../PROJECT_STATUS.md), U2).
