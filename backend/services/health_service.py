"""Health checks for the backend and the infrastructure it depends on.

Status semantics:

* ``healthy``   – every enabled check is up.
* ``degraded``  – a non-critical dependency (e.g. the MQTT broker) is down; the API still works.
* ``unhealthy`` – a critical dependency (the database) is down; the API cannot serve data.

All values are measured at request time; nothing is hard-coded.
"""

from __future__ import annotations

import socket
import time
from datetime import UTC, datetime

from flask import current_app
from sqlalchemy import text

from backend.extensions import db
from backend.schemas.health import ComponentCheck, HealthReport
from backend.version import API_VERSION, SERVICE_NAME, __version__

_PROCESS_STARTED = time.monotonic()


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def check_database() -> ComponentCheck:
    start = time.perf_counter()
    try:
        db.session.execute(text("SELECT 1")).scalar_one()
        return ComponentCheck(status="up", critical=True, check="sql_select_1", latency_ms=_elapsed_ms(start))
    except Exception as exc:  # noqa: BLE001 - any failure means the database is unavailable
        db.session.rollback()
        current_app.logger.warning("Database health check failed: %s", exc.__class__.__name__)
        return ComponentCheck(
            status="down",
            critical=True,
            check="sql_select_1",
            latency_ms=_elapsed_ms(start),
            detail=f"Database query failed ({exc.__class__.__name__}).",
        )


def check_mqtt_broker() -> ComponentCheck:
    """TCP reachability of the broker. Protocol-level checks are added with the ingestion service."""
    if not current_app.config["MQTT_HEALTHCHECK_ENABLED"]:
        return ComponentCheck(status="disabled", critical=False, check="tcp_connect", detail="Check disabled.")
    host = current_app.config["MQTT_BROKER_HOST"]
    port = current_app.config["MQTT_BROKER_PORT"]
    timeout = current_app.config["MQTT_HEALTHCHECK_TIMEOUT_SECONDS"]
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return ComponentCheck(
            status="up", critical=False, check="tcp_connect", latency_ms=_elapsed_ms(start), detail=f"{host}:{port}"
        )
    except OSError as exc:
        return ComponentCheck(
            status="down",
            critical=False,
            check="tcp_connect",
            latency_ms=_elapsed_ms(start),
            detail=f"{host}:{port} unreachable ({exc.__class__.__name__}).",
        )


def check_frozen_models() -> ComponentCheck:
    """Verify the experiment manifest sidecar before loading the frozen inference artifacts."""
    start = time.perf_counter()
    try:
        from backend.services.model_registry import load_verified_manifest
        from backend.services.model_runtime import load_models

        manifest = load_verified_manifest()
        load_models()
        experiment_id = manifest.get("experiment_id", "phase4-fast-20261218")
        return ComponentCheck(
            status="up",
            critical=False,
            check="manifest_sha256_and_artifacts",
            latency_ms=_elapsed_ms(start),
            detail=f"{experiment_id}: manifest SHA-256 verified; artifacts loaded",
        )
    except Exception as exc:  # noqa: BLE001 - readiness must degrade, never crash the request
        current_app.logger.warning("Frozen model readiness check failed: %s", exc.__class__.__name__)
        return ComponentCheck(
            status="down",
            critical=False,
            check="manifest_sha256_and_artifacts",
            latency_ms=_elapsed_ms(start),
            detail=f"Frozen model readiness failed ({exc.__class__.__name__}).",
        )


def build_health_report() -> HealthReport:
    checks = {
        "database": check_database(),
        "mqtt_broker": check_mqtt_broker(),
        "frozen_models": check_frozen_models(),
    }
    if any(c.critical and c.status == "down" for c in checks.values()):
        status = "unhealthy"
    elif any(c.status == "down" for c in checks.values()):
        status = "degraded"
    else:
        status = "healthy"
    return HealthReport(
        status=status,
        service=SERVICE_NAME,
        version=__version__,
        api_version=API_VERSION,
        environment=current_app.config["ENV_NAME"],
        timestamp=datetime.now(UTC),
        uptime_seconds=round(time.monotonic() - _PROCESS_STARTED, 3),
        checks=checks,
    )
