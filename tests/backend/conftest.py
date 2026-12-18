"""Shared fixtures for backend tests. Every app uses the deterministic ``testing`` configuration."""

from __future__ import annotations

import socket
from collections.abc import Callable

import pytest
from flask import Flask

from backend.app import create_app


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
