"""Flask backend for the Explainable AI-Based Remote Cardiovascular Monitoring framework."""

from backend.version import API_VERSION, SERVICE_NAME, __version__

__all__ = ["API_VERSION", "SERVICE_NAME", "__version__", "create_app"]


def create_app(*args, **kwargs):
    """Lazy import so ``import backend`` stays lightweight (e.g. for version lookups)."""
    from backend.app import create_app as _create_app

    return _create_app(*args, **kwargs)
