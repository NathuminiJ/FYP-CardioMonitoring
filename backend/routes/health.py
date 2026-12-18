"""``GET /api/v1/health`` – liveness and dependency status."""

from __future__ import annotations

from backend.responses import api_error, api_success
from backend.routes import api_v1
from backend.services.health_service import build_health_report


@api_v1.get("/health")
def health():
    report = build_health_report().model_dump(mode="json")
    if report["status"] == "unhealthy":
        return api_error(
            "SERVICE_UNHEALTHY",
            "One or more critical dependencies are unavailable.",
            503,
            details=report,
        )
    return api_success(report)
