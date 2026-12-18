"""Tests for the structured error envelope and authentication errors."""

from __future__ import annotations

from datetime import timedelta

import pytest
from flask import request
from flask_jwt_extended import create_access_token, jwt_required
from pydantic import BaseModel, Field

from backend.errors import APIError


class _Reading(BaseModel):
    heart_rate_bpm: int = Field(ge=20, le=300)


@pytest.fixture
def app_with_test_routes(make_app):
    app = make_app()

    @app.get("/api/v1/_test/boom")
    def boom():
        raise RuntimeError("database password is hunter2 at /private/path")

    @app.get("/api/v1/_test/conflict")
    def conflict():
        raise APIError("DEVICE_ALREADY_ASSIGNED", "Device is already assigned.", 409, {"device_id": "dev-1"})

    @app.post("/api/v1/_test/validate")
    def validate():
        _Reading.model_validate(request.get_json())
        return {"ok": True}

    @app.post("/api/v1/_test/upload")
    def upload():
        return {"bytes": len(request.get_data())}

    @app.get("/api/v1/_test/protected")
    @jwt_required()
    def protected():
        return {"ok": True}

    return app


def _assert_error_envelope(response, status: int, code: str) -> dict:
    assert response.status_code == status
    body = response.get_json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert body["meta"]["request_id"] == response.headers["X-Request-ID"]
    return body


def test_unknown_route_returns_structured_404(client):
    _assert_error_envelope(client.get("/api/v1/does-not-exist"), 404, "RESOURCE_NOT_FOUND")


def test_unhandled_exception_returns_generic_500_without_leaking_details(app_with_test_routes):
    response = app_with_test_routes.test_client().get("/api/v1/_test/boom")

    body = _assert_error_envelope(response, 500, "INTERNAL_SERVER_ERROR")
    assert body["error"]["details"] is None
    text = response.get_data(as_text=True)
    assert "hunter2" not in text
    assert "/private/path" not in text
    assert "Traceback" not in text


def test_api_error_uses_declared_status_code_and_details(app_with_test_routes):
    response = app_with_test_routes.test_client().get("/api/v1/_test/conflict")

    body = _assert_error_envelope(response, 409, "DEVICE_ALREADY_ASSIGNED")
    assert body["error"]["details"] == {"device_id": "dev-1"}


def test_validation_error_returns_422_with_field_details(app_with_test_routes):
    response = app_with_test_routes.test_client().post("/api/v1/_test/validate", json={"heart_rate_bpm": 900})

    body = _assert_error_envelope(response, 422, "VALIDATION_ERROR")
    assert body["error"]["details"][0]["field"] == "heart_rate_bpm"


def test_oversized_payload_returns_413(app_with_test_routes):
    payload = b"x" * (1024 * 1024 + 1)

    response = app_with_test_routes.test_client().post(
        "/api/v1/_test/upload", data=payload, content_type="application/octet-stream"
    )

    _assert_error_envelope(response, 413, "PAYLOAD_TOO_LARGE")


def test_protected_route_requires_token(app_with_test_routes):
    response = app_with_test_routes.test_client().get("/api/v1/_test/protected")

    _assert_error_envelope(response, 401, "UNAUTHORIZED")


def test_protected_route_rejects_invalid_token(app_with_test_routes):
    response = app_with_test_routes.test_client().get(
        "/api/v1/_test/protected", headers={"Authorization": "Bearer not-a-real-token"}
    )

    _assert_error_envelope(response, 401, "UNAUTHORIZED")


def test_protected_route_rejects_expired_token(app_with_test_routes):
    with app_with_test_routes.app_context():
        token = create_access_token(identity="clinician-1", expires_delta=timedelta(seconds=-1))

    response = app_with_test_routes.test_client().get(
        "/api/v1/_test/protected", headers={"Authorization": f"Bearer {token}"}
    )

    _assert_error_envelope(response, 401, "TOKEN_EXPIRED")


def test_protected_route_accepts_valid_token(app_with_test_routes):
    with app_with_test_routes.app_context():
        token = create_access_token(identity="clinician-1")

    response = app_with_test_routes.test_client().get(
        "/api/v1/_test/protected", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.get_json() == {"ok": True}
