"""Versioned API blueprint. Route modules attach themselves to ``api_v1`` on import."""

from flask import Blueprint

from backend.version import API_VERSION

api_v1 = Blueprint("api_v1", __name__, url_prefix=f"/api/{API_VERSION}")

from backend.routes import health  # noqa: E402,F401  (registers routes on the blueprint)

__all__ = ["api_v1"]
