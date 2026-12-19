"""Shared fixtures for backend tests. Every app uses the deterministic ``testing`` configuration."""

from __future__ import annotations

import socket
from collections.abc import Callable

import pytest
from flask import Flask

from backend.app import create_app

TEST_DEMO_PASSWORD = "TestDemoPass!2026"  # test-only fixture; never used outside pytest


@pytest.fixture
def make_app() -> Callable[..., Flask]:
    def _make(**overrides) -> Flask:
        return create_app("testing", overrides or None)

    return _make


@pytest.fixture
def app(make_app) -> Flask:
    return make_app()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seeded(app, monkeypatch):
    """Deterministic local demo fixtures with a test-only password from the environment."""
    monkeypatch.setenv("CARDIOMON_DEMO_PASSWORD", TEST_DEMO_PASSWORD)
    with app.app_context():
        from backend.services.demo import seed_demo

        result = seed_demo(environment="testing")
    return result


@pytest.fixture
def auth_headers(client, seeded):
    def _login(email: str, password: str | None = None) -> dict[str, str]:
        response = client.post("/api/v1/auth/login", json={"email": email, "password": password or TEST_DEMO_PASSWORD})
        assert response.status_code == 200, response.get_json()
        return {"Authorization": f"Bearer {response.get_json()['data']['access_token']}"}

    return _login


@pytest.fixture
def unused_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def listening_tcp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        yield sock.getsockname()[1]
