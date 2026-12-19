"""Environment-driven settings for the Flask backend.

Values are read from process environment variables, optionally populated from
the project-root ``.env`` file (never committed). The ``testing`` environment is
fully deterministic and ignores ``.env`` so automated tests cannot be affected
by a developer's local configuration.
"""

from __future__ import annotations

import logging
import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENVIRONMENTS = ("development", "testing", "production")
PLACEHOLDER_SECRETS = {"", "change-me", "changeme", "secret", "dev"}
MIN_SECRET_LENGTH = 32

logger = logging.getLogger(__name__)


class ConfigurationError(RuntimeError):
    """Raised when the backend cannot start safely with the supplied configuration."""


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: list[str]) -> list[str]:
    value = os.getenv(name)
    if value is None:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_database_url(url: str) -> str:
    """Resolve relative SQLite paths against the project root and create their parent directory.

    ``sqlite:///backend/instance/app.db`` (relative) becomes an absolute path so the
    database location does not depend on the current working directory. Absolute
    paths and non-SQLite URLs are returned unchanged.
    """
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url in {"sqlite://", "sqlite:///:memory:"}:
        return url
    raw_path = url[len(prefix) :]
    if raw_path.startswith("/"):
        return url
    absolute = (PROJECT_ROOT / raw_path).resolve()
    absolute.parent.mkdir(parents=True, exist_ok=True)
    return f"{prefix}{absolute}"


def _secret(name: str, env_name: str) -> str:
    value = os.getenv(name, "").strip()
    if value.lower() not in PLACEHOLDER_SECRETS and len(value) >= MIN_SECRET_LENGTH:
        return value
    if env_name == "production":
        raise ConfigurationError(
            f"{name} must be set to a random value of at least {MIN_SECRET_LENGTH} characters in production."
        )
    logger.warning(
        "%s is not set (or too weak); using an ephemeral random value. Sessions and tokens will not "
        "survive a restart. Run scripts/install_dependencies.sh to create a .env with generated secrets.",
        name,
    )
    return secrets.token_urlsafe(48)


def load_settings(env_name: str | None = None, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the Flask configuration mapping for ``env_name``."""
    if env_name is None:
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        env_name = os.getenv("APP_ENV", "development")
    env_name = env_name.strip().lower()
    if env_name not in ENVIRONMENTS:
        raise ConfigurationError(f"Unknown APP_ENV {env_name!r}; expected one of {ENVIRONMENTS}.")

    settings: dict[str, Any] = {
        "ENV_NAME": env_name,
        "TESTING": env_name == "testing",
        "DEBUG": False,
        "MAX_CONTENT_LENGTH": 1024 * 1024,
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        "PROPAGATE_EXCEPTIONS": False,
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_BLOCKLIST_ENABLED": True,
        "JWT_BLOCKLIST_TOKEN_CHECKS": ["access", "refresh"],
    }

    if env_name == "testing":
        settings.update(
            {
                "SECRET_KEY": "testing-secret-key-not-for-production-use-0123456789",
                "JWT_SECRET_KEY": "testing-jwt-secret-key-not-for-production-use-0123456789",
                "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=5),
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "CORS_ALLOWED_ORIGINS": ["http://localhost:3000"],
                "BACKEND_HOST": "127.0.0.1",
                "BACKEND_PORT": 5001,
                "LOG_LEVEL": "WARNING",
                "MQTT_BROKER_HOST": "127.0.0.1",
                "MQTT_BROKER_PORT": 1883,
                "MQTT_HEALTHCHECK_ENABLED": False,
                "MQTT_HEALTHCHECK_TIMEOUT_SECONDS": 0.2,
            }
        )
    else:
        settings.update(
            {
                "DEBUG": _env_bool("FLASK_DEBUG", False),
                "SECRET_KEY": _secret("SECRET_KEY", env_name),
                "JWT_SECRET_KEY": _secret("JWT_SECRET_KEY", env_name),
                "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_MINUTES", "30"))),
                "SQLALCHEMY_DATABASE_URI": resolve_database_url(
                    os.getenv("DATABASE_URL", "sqlite:///backend/instance/cardiomonitoring_dev.db")
                ),
                "CORS_ALLOWED_ORIGINS": _env_list(
                    "CORS_ALLOWED_ORIGINS",
                    ["http://127.0.0.1:8000", "http://localhost:8000", "http://localhost:3000"],
                ),
                "BACKEND_HOST": os.getenv("BACKEND_HOST", "127.0.0.1"),
                "BACKEND_PORT": int(os.getenv("BACKEND_PORT", "5001")),
                "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO").upper(),
                "MQTT_BROKER_HOST": os.getenv("MQTT_BROKER_HOST", "127.0.0.1"),
                "MQTT_BROKER_PORT": int(os.getenv("MQTT_BROKER_PORT", "1883")),
                "MQTT_HEALTHCHECK_ENABLED": _env_bool("MQTT_HEALTHCHECK_ENABLED", True),
                "MQTT_HEALTHCHECK_TIMEOUT_SECONDS": float(os.getenv("MQTT_HEALTHCHECK_TIMEOUT_SECONDS", "0.5")),
            }
        )

    if "*" in settings["CORS_ALLOWED_ORIGINS"]:
        raise ConfigurationError("Wildcard CORS origins are not permitted; list explicit origins.")

    if overrides:
        settings.update(overrides)
    return settings
