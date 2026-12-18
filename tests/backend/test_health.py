"""Tests for ``GET /api/v1/health``."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from backend.version import API_VERSION, SERVICE_NAME, __version__

HEALTH_URL = "/api/v1/health"


def test_health_reports_healthy_with_version(client):
    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    body = response.get_json()
    assert body["success"] is True
    assert body["error"] is None
    data = body["data"]
    assert data["status"] == "healthy"
    assert data["service"] == SERVICE_NAME
    assert data["version"] == __version__
    assert data["api_version"] == API_VERSION
    assert data["environment"] == "testing"
    assert data["uptime_seconds"] >= 0
    assert data["checks"]["database"]["status"] == "up"
    assert data["checks"]["database"]["critical"] is True
    assert data["checks"]["database"]["latency_ms"] >= 0
    assert data["checks"]["mqtt_broker"]["status"] == "disabled"


def test_health_envelope_meta_and_utc_timestamp(client):
    body = client.get(HEALTH_URL).get_json()

    assert set(body) == {"success", "data", "error", "meta"}
    assert body["meta"]["api_version"] == API_VERSION
    for value in (body["meta"]["timestamp"], body["data"]["timestamp"]):
        assert value.endswith("Z")
        assert datetime.fromisoformat(value).utcoffset() == timedelta(0)


def test_health_sets_request_id_and_security_headers(client):
    response = client.get(HEALTH_URL)

    request_id = response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert response.get_json()["meta"]["request_id"] == request_id
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_health_echoes_valid_client_request_id(client):
    response = client.get(HEALTH_URL, headers={"X-Request-ID": "dashboard-req-0001"})

    assert response.headers["X-Request-ID"] == "dashboard-req-0001"
    assert response.get_json()["meta"]["request_id"] == "dashboard-req-0001"


def test_health_replaces_malformed_client_request_id(client):
    response = client.get(HEALTH_URL, headers={"X-Request-ID": "<script>alert(1)</script>"})

    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_health_degraded_when_mqtt_broker_unreachable(make_app, unused_tcp_port):
    app = make_app(MQTT_HEALTHCHECK_ENABLED=True, MQTT_BROKER_PORT=unused_tcp_port)

    response = app.test_client().get(HEALTH_URL)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["status"] == "degraded"
    assert data["checks"]["mqtt_broker"]["status"] == "down"
    assert data["checks"]["mqtt_broker"]["critical"] is False
    assert data["checks"]["database"]["status"] == "up"


def test_health_reports_mqtt_up_when_broker_port_accepts_connections(make_app, listening_tcp_port):
    app = make_app(MQTT_HEALTHCHECK_ENABLED=True, MQTT_BROKER_PORT=listening_tcp_port)

    data = app.test_client().get(HEALTH_URL).get_json()["data"]

    assert data["status"] == "healthy"
    assert data["checks"]["mqtt_broker"]["status"] == "up"
    assert data["checks"]["mqtt_broker"]["check"] == "tcp_connect"


def test_health_unhealthy_returns_503_when_database_unavailable(make_app, tmp_path):
    unreachable = tmp_path / "missing-directory" / "cardiomonitoring.db"
    app = make_app(SQLALCHEMY_DATABASE_URI=f"sqlite:///{unreachable}")

    response = app.test_client().get(HEALTH_URL)

    assert response.status_code == 503
    body = response.get_json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "SERVICE_UNHEALTHY"
    assert body["error"]["details"]["status"] == "unhealthy"
    assert body["error"]["details"]["checks"]["database"]["status"] == "down"
    assert str(tmp_path) not in response.get_data(as_text=True)


def test_health_rejects_unsupported_method(client):
    response = client.post(HEALTH_URL)

    assert response.status_code == 405
    assert response.get_json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "GET" in response.headers["Allow"]


def test_health_cors_allows_only_configured_origins(client):
    allowed = client.get(HEALTH_URL, headers={"Origin": "http://localhost:3000"})
    blocked = client.get(HEALTH_URL, headers={"Origin": "https://attacker.example"})

    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "Access-Control-Allow-Origin" not in blocked.headers


def test_health_sends_no_cors_headers_without_origin(client):
    response = client.get(HEALTH_URL)

    assert "Access-Control-Allow-Origin" not in response.headers
