from __future__ import annotations

from flask import request
from flask_jwt_extended import get_jwt, jwt_required

from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db
from backend.responses import api_success
from backend.routes import api_v1
from backend.schemas.auth import LoginRequest
from backend.services.audit import log_audit
from backend.services.auth import issue_tokens, revoke_token
from backend.services.security import verify_password


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


@api_v1.post("/auth/login")
def login():
    payload = LoginRequest.model_validate(request.get_json(silent=True) or {})
    user = db.session.scalar(db.select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(user.password_hash, payload.password) or not user.is_active_account:
        log_audit(
            action="auth.login", resource_type="user", outcome="failure", details={"email": payload.email.lower()}
        )
        db.session.commit()
        raise APIError("UNAUTHORIZED", "Invalid credentials or inactive account.", 401)
    user.touch_login()
    tokens = issue_tokens(user)
    log_audit(action="auth.login", resource_type="user", resource_id=user.id, outcome="success", actor_user_id=user.id)
    db.session.commit()
    return api_success({"user": _user_payload(user), **tokens})


@api_v1.post("/auth/refresh")
@jwt_required(refresh=True)
def refresh():
    identity = get_jwt()["sub"]
    user = db.session.get(User, identity)
    if user is None or not user.is_active_account:
        raise APIError("UNAUTHORIZED", "Account is not active or does not exist.", 401)
    tokens = issue_tokens(user)
    # rotate refresh by revoking old refresh token
    revoke_token(get_jwt(), reason="refresh_rotated")
    log_audit(action="auth.refresh", resource_type="user", resource_id=user.id, actor_user_id=user.id)
    db.session.commit()
    return api_success(tokens)


@api_v1.post("/auth/logout")
@jwt_required(verify_type=False)
def logout():
    jwt_payload = get_jwt()
    revoke_token(jwt_payload, reason="logout")
    identity = jwt_payload.get("sub")
    log_audit(action="auth.logout", resource_type="user", resource_id=identity, actor_user_id=identity)
    db.session.commit()
    return api_success({"logged_out": True})


@api_v1.get("/auth/me")
@jwt_required()
def me():
    identity = get_jwt()["sub"]
    user = db.session.get(User, identity)
    if user is None:
        raise APIError("UNAUTHORIZED", "Account does not exist.", 401)
    return api_success(_user_payload(user))
