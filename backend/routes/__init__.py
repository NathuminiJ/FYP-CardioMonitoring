"""Versioned API blueprint. Route modules attach themselves to ``api_v1`` on import."""

from flask import Blueprint

from backend.version import API_VERSION

api_v1 = Blueprint("api_v1", __name__, url_prefix=f"/api/{API_VERSION}")

from backend.routes import (  # noqa: E402,F401 - routes must attach to the blueprint above
    auth,
    clinical,  # noqa: E402,F401
    contextual,  # noqa: E402,F401
    devices,  # noqa: E402,F401
    health,  # noqa: E402,F401
    patients,  # noqa: E402,F401
    predictions,  # noqa: E402,F401
    recordings,  # noqa: E402,F401
    telemetry,  # noqa: E402,F401
)

__all__ = ["api_v1"]
