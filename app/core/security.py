"""Password hashing and JWT handling."""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

_hasher = PasswordHasher()
# Verified when the user does not exist, so login time does not reveal valid emails.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))
_ISSUER = "incidentiq"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        _hasher.verify(hashed or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return hashed is not None


def needs_rehash(hashed: str) -> bool:
    return _hasher.check_needs_rehash(hashed)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode(), right.encode())


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    token_id: uuid.UUID
    token_version: int
    expires_at: datetime


def create_token(
    settings: Settings, *, user_id: uuid.UUID, token_version: int, kind: str
) -> tuple[str, TokenClaims]:
    lifetime = (
        timedelta(minutes=settings.access_token_minutes)
        if kind == "access"
        else timedelta(days=settings.refresh_token_days)
    )
    now = datetime.now(UTC)
    claims = TokenClaims(user_id, uuid.uuid4(), token_version, now + lifetime)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "jti": str(claims.token_id),
            "ver": token_version,
            "typ": kind,
            "iss": _ISSUER,
            "iat": now,
            "exp": claims.expires_at,
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, claims


def decode_token(settings: Settings, token: str, *, kind: str) -> TokenClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=_ISSUER,
            options={"require": ["exp", "sub", "jti", "typ"]},
        )
        if payload["typ"] != kind:
            raise AuthenticationError()
        return TokenClaims(
            uuid.UUID(payload["sub"]),
            uuid.UUID(payload["jti"]),
            int(payload["ver"]),
            datetime.fromtimestamp(payload["exp"], UTC),
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AuthenticationError() from exc
