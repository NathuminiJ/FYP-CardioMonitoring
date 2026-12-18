"""Structured error handling.

Every error leaving the API uses the standard envelope (see
:mod:`backend.responses`). Unexpected exceptions are logged server-side with
the request ID and returned to the client as a generic 500 so no stack
traces, SQL or file paths are leaked.
"""

from __future__ import annotations

import logging
from typing import Any

from flask import Flask
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

from backend.responses import api_error, current_request_id

logger = logging.getLogger(__name__)

HTTP_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "RESOURCE_NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_SERVER_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


class APIError(Exception):
    """Raise from route or service code to return a structured, client-safe error."""

    def __init__(self, code: str, message: str, status: int = 400, details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details


def _validation_details(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {"field": ".".join(str(part) for part in err["loc"]), "message": err["msg"], "type": err["type"]}
        for err in exc.errors(include_url=False, include_input=False)
    ]


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(APIError)
    def handle_api_error(exc: APIError):
        return api_error(exc.code, exc.message, exc.status, exc.details)

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError):
        return api_error("VALIDATION_ERROR", "Request validation failed.", 422, _validation_details(exc))

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        status = exc.code or 500
        code = HTTP_ERROR_CODES.get(status, "HTTP_ERROR")
        headers: dict[str, str] = {}
        if status == 405 and getattr(exc, "valid_methods", None):
            headers["Allow"] = ", ".join(sorted(exc.valid_methods))
        message = exc.description if status < 500 else "The server could not complete the request."
        return api_error(code, message, status, headers=headers)

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc: Exception):
        logger.exception("Unhandled exception (request_id=%s)", current_request_id(), exc_info=exc)
        return api_error("INTERNAL_SERVER_ERROR", "An unexpected error occurred.", 500)
