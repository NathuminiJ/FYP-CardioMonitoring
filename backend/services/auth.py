from __future__ import annotations

from datetime import UTC, datetime
from functools import wraps

from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt_identity,
    verify_jwt_in_request,
)

from backend.database.models.auth import RevokedToken
from backend.database.models.user import User
from backend.errors import APIError
from backend.extensions import db


def _dt_from_ts(ts: int | None) -> datetime | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=UTC)


def issue_tokens(user: User) -> dict:
    claims = {"role": user.role, "email": user.email, "name": user.name}
    access = create_access_token(identity=user.id, additional_claims=claims)
    refresh = create_refresh_token(identity=user.id, additional_claims={"role": user.role})
    return {"access_token": access, "refresh_token": refresh, "token_type": "Bearer"}


def revoke_token(jwt_payload: dict, reason: str = "logout") -> None:
    jti = jwt_payload.get("jti")
    if not jti:
        return
    existing = db.session.scalar(db.select(RevokedToken).where(RevokedToken.jti == jti))
    if existing:
        return
    db.session.add(
        RevokedToken(
            jti=jti,
            token_type=jwt_payload.get("type", "access"),
            user_id=jwt_payload.get("sub"),
            expires_at=_dt_from_ts(jwt_payload.get("exp")),
            reason=reason,
        )
    )


def is_token_revoked(jwt_payload: dict) -> bool:
    jti = jwt_payload.get("jti")
    if not jti:
        return True
    return db.session.scalar(db.select(RevokedToken.id).where(RevokedToken.jti == jti)) is not None


def current_user() -> User:
    verify_jwt_in_request()
    user_id = get_jwt_identity()
    user = db.session.get(User, user_id)
    if user is None or not user.is_active_account:
        raise APIError("UNAUTHORIZED", "Account is not active or does not exist.", 401)
    return user


def require_roles(*roles: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if roles and user.role not in roles:
                raise APIError("FORBIDDEN", "You do not have permission to perform this action.", 403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        current_user()
        return fn(*args, **kwargs)

    return wrapper
