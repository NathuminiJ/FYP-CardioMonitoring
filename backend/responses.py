"""Standard response envelope shared by every API endpoint.

Success::

    {"success": true,  "data": {...}, "error": null, "meta": {...}}

Error::

    {"success": false, "data": null, "error": {"code": "...", "message": "...", "details": ...}, "meta": {...}}

``meta`` always contains ``request_id`` (also returned in the ``X-Request-ID``
header), an ISO 8601 UTC ``timestamp`` and the ``api_version``.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from flask import Response, g, has_request_context, jsonify, request

from backend.schemas.envelope import ErrorBody, ResponseMeta
from backend.version import API_VERSION

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def utc_now() -> datetime:
    return datetime.now(UTC)


def assign_request_id() -> str:
    """Use a well-formed client-supplied request ID, otherwise generate one."""
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    g.request_id = supplied if _VALID_REQUEST_ID.match(supplied) else uuid.uuid4().hex
    return g.request_id


def current_request_id() -> str:
    if has_request_context():
        return getattr(g, "request_id", None) or assign_request_id()
    return uuid.uuid4().hex


def build_meta() -> dict[str, Any]:
    meta = ResponseMeta(request_id=current_request_id(), timestamp=utc_now(), api_version=API_VERSION)
    return meta.model_dump(mode="json")


def api_success(data: Any, status: int = 200, headers: dict[str, str] | None = None) -> tuple[Response, int]:
    response = jsonify({"success": True, "data": data, "error": None, "meta": build_meta()})
    if headers:
        response.headers.update(headers)
    return response, status


def api_error(
    code: str,
    message: str,
    status: int,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[Response, int]:
    error = ErrorBody(code=code, message=message, details=details).model_dump(mode="json")
    response = jsonify({"success": False, "data": None, "error": error, "meta": build_meta()})
    if headers:
        response.headers.update(headers)
    return response, status
