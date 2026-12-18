"""Tests for environment-driven configuration safety."""

from __future__ import annotations

import logging

import pytest

from backend.config import settings as settings_module
from backend.config.settings import ConfigurationError, load_settings, resolve_database_url

STRONG_SECRET = "a" * 24 + "B" * 24


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("SECRET_KEY", "JWT_SECRET_KEY", "CORS_ALLOWED_ORIGINS", "FLASK_DEBUG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    return monkeypatch


def test_production_refuses_to_start_without_secrets(clean_env):
    with pytest.raises(ConfigurationError, match="SECRET_KEY"):
        load_settings("production")


def test_production_rejects_placeholder_secret(clean_env):
    clean_env.setenv("SECRET_KEY", "change-me")
    clean_env.setenv("JWT_SECRET_KEY", STRONG_SECRET)

    with pytest.raises(ConfigurationError):
        load_settings("production")


def test_production_accepts_strong_secrets_and_disables_debug(clean_env):
    clean_env.setenv("SECRET_KEY", STRONG_SECRET)
    clean_env.setenv("JWT_SECRET_KEY", STRONG_SECRET[::-1])

    settings = load_settings("production")

    assert settings["SECRET_KEY"] == STRONG_SECRET
    assert settings["DEBUG"] is False


def test_development_generates_ephemeral_secrets_with_warning(clean_env, caplog):
    with caplog.at_level(logging.WARNING, logger=settings_module.__name__):
        first = load_settings("development")
        second = load_settings("development")

    assert len(first["SECRET_KEY"]) >= 32
    assert first["SECRET_KEY"] != second["SECRET_KEY"]
    assert "ephemeral" in caplog.text


def test_wildcard_cors_origin_is_rejected(clean_env):
    clean_env.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(ConfigurationError, match="CORS"):
        load_settings("development")


def test_unknown_environment_is_rejected():
    with pytest.raises(ConfigurationError):
        load_settings("staging")


def test_relative_sqlite_path_resolves_against_project_root(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_module, "PROJECT_ROOT", tmp_path)

    resolved = resolve_database_url("sqlite:///backend/instance/dev.db")

    assert resolved == f"sqlite:///{tmp_path / 'backend' / 'instance' / 'dev.db'}"
    assert (tmp_path / "backend" / "instance").is_dir()


@pytest.mark.parametrize(
    "url",
    ["sqlite:////var/data/app.db", "sqlite:///:memory:", "postgresql://user@localhost/cardio"],
)
def test_absolute_memory_and_non_sqlite_urls_are_unchanged(url):
    assert resolve_database_url(url) == url
