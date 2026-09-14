import secrets
from datetime import timedelta

import jwt
from app.utils.documents import object_id, utcnow
from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
# Equal-cost verification for unknown accounts, to reduce email enumeration by timing.
DUMMY_HASH = password_hash.hash(secrets.token_urlsafe(32))


def issue_token(user_id: str, config) -> str:
    now = utcnow()
    return jwt.encode(
        {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(minutes=config.access_token_expire_minutes),
            "iss": "suchana",
            "aud": "suchana-app",
        },
        config.jwt_secret.get_secret_value(),
        algorithm=config.jwt_algorithm,
    )


def decode_token(token: str, config) -> dict:
    try:
        claims = jwt.decode(
            token,
            config.jwt_secret.get_secret_value(),
            algorithms=[config.jwt_algorithm],
            issuer="suchana",
            audience="suchana-app",
            options={"require": ["sub", "exp", "iat"]},
        )
        object_id(claims["sub"])
        return claims
    except (jwt.PyJWTError, HTTPException, TypeError, KeyError) as exc:
        raise HTTPException(
            401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}
        ) from exc


async def user_from_token(token: str, app):
    claims = decode_token(token, app.state.config)
    user = await app.state.db.users.find_one({"_id": object_id(claims["sub"])})
    if not user or user.get("role") != "admin":
        raise HTTPException(401, "Account unavailable")
    return user


async def current_user(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)
):
    if credentials is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return await user_from_token(credentials.credentials, request.app)


def detector_key(request: Request, x_detector_key: str | None = Header(default=None)):
    expected = request.app.state.config.detector_api_key.get_secret_value()
    if not x_detector_key or not secrets.compare_digest(x_detector_key, expected):
        raise HTTPException(401, "Invalid detector API key")
