"""Passwords and login tokens.

Passwords: stored only as Argon2 hashes. A hash is one-way: we can check a password against
it, but nobody (including us, or someone who steals the database) can turn it back into the
password. Argon2 is deliberately slow and memory-hungry, so guessing is expensive.

Tokens: after login the user gets a JWT, a small signed text that says "user X, role Y,
valid until T". The API checks the signature on every request instead of looking up a
session. Anyone can *read* a JWT, so it never contains secrets; only we can *sign* one.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # library defaults follow the current OWASP recommendation

# Used when a login names an unknown user: we still run one verification so the response
# takes as long as for a real user. Otherwise timing would reveal which emails exist.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _matches(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:  # unknown user, or a user with no password set yet
        _matches(_DUMMY_HASH, password)  # spend the same time; the result is ignored
        return False
    return _matches(password_hash, password)


class InvalidTokenError(Exception):
    """The token is missing, expired, tampered with, or not ours."""


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    now: datetime | None = None,
    sign_in_id: uuid.UUID | None = None,
) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": str(user_id),  # "subject": who the token is about
        "role": role,  # convenience for the frontend; the API re-reads the role from the DB
        "iat": issued,  # issued at
        "exp": issued + timedelta(minutes=settings.access_token_minutes),  # expires
        "typ": "access",
    }
    if sign_in_id:
        claims["sid"] = str(sign_in_id)  # refused as soon as this sign-in is ended
    return jwt.encode(
        claims, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID | None]:
    """Returns the user id and the sign-in it belongs to, or raises InvalidTokenError."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            # Pin the algorithm: never let the token choose it (a classic JWT attack).
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
        if claims.get("typ") != "access":
            raise InvalidTokenError("not an access token")
        sign_in = claims.get("sid")
        return uuid.UUID(claims["sub"]), uuid.UUID(sign_in) if sign_in else None
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc
