"""Application factory for the Flask backend."""

from __future__ import annotations

import logging
from typing import Any

from flask import Flask, Response

from backend.config import load_settings
from backend.database import MIGRATIONS_DIR
from backend.errors import register_error_handlers
from backend.extensions import cors, db, jwt, migrate
from backend.responses import REQUEST_ID_HEADER, api_error, assign_request_id, current_request_id

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def create_app(env_name: str | None = None, overrides: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(load_settings(env_name, overrides))
    app.json.sort_keys = False

    _configure_logging(app)
    _init_extensions(app)
    _register_request_hooks(app)
    register_error_handlers(app)
    _register_auth_callbacks()

    from backend.database.bootstrap import init_db
    from backend.routes import api_v1

    app.register_blueprint(api_v1)
    with app.app_context():
        init_db()
    return app


def _configure_logging(app: Flask) -> None:
    level = getattr(logging, app.config["LOG_LEVEL"], logging.INFO)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=level, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    logging.getLogger("backend").setLevel(level)
    app.logger.setLevel(level)


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))
    jwt.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ALLOWED_ORIGINS"]}},
        expose_headers=[REQUEST_ID_HEADER],
        supports_credentials=False,
        always_send=False,  # CORS headers only for browser requests from an allowed Origin
    )
    _register_auth_callbacks()


def _register_auth_callbacks() -> None:
    from backend.services.auth import is_token_revoked

    @jwt.token_in_blocklist_loader
    def check_revoked(_jwt_header: dict, jwt_payload: dict):
        return is_token_revoked(jwt_payload)

    @jwt.unauthorized_loader
    def missing_token(_reason: str):
        return api_error("UNAUTHORIZED", "A valid access token is required.", 401)

    @jwt.invalid_token_loader
    def invalid_token(_reason: str):
        return api_error("UNAUTHORIZED", "The access token is invalid.", 401)

    @jwt.expired_token_loader
    def expired_token(_jwt_header: dict, _jwt_payload: dict):
        return api_error("TOKEN_EXPIRED", "The access token has expired.", 401)

    @jwt.revoked_token_loader
    def revoked_token(_jwt_header: dict, _jwt_payload: dict):
        return api_error("TOKEN_REVOKED", "The access token has been revoked.", 401)

    @jwt.needs_fresh_token_loader
    def stale_token(_jwt_header: dict, _jwt_payload: dict):
        return api_error("FRESH_TOKEN_REQUIRED", "A fresh access token is required.", 401)


def _register_request_hooks(app: Flask) -> None:
    @app.before_request
    def attach_request_id() -> None:
        assign_request_id()

    @app.after_request
    def add_response_headers(response: Response) -> Response:
        response.headers[REQUEST_ID_HEADER] = current_request_id()
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response
