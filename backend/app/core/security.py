"""Security primitives: Argon2id password hashing and JWT access tokens.

Refresh tokens are opaque random strings; only their SHA-256 hashes are stored
so a database leak does not expose usable credentials (see
``app.services.auth.token_service`` for rotation and reuse detection).
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import HashingError, InvalidHashError, VerificationError

from app.core.config import Settings, get_settings

_hasher: Optional[PasswordHasher] = None


def get_password_hasher(settings: Optional[Settings] = None) -> PasswordHasher:
    """Return the configured Argon2id hasher (process-wide singleton)."""
    global _hasher
    if _hasher is None:
        cfg = settings or get_settings()
        _hasher = PasswordHasher(
            time_cost=cfg.password_hash_time_cost,
            memory_cost=cfg.password_hash_memory_cost,
            parallelism=cfg.password_hash_parallelism,
            hash_len=32,
            salt_len=16,
        )
    return _hasher


def reset_password_hasher() -> None:
    """Drop the cached hasher (used when settings change between tests)."""
    global _hasher
    _hasher = None


def hash_password(plain_password: str) -> str:
    """Hash a password with Argon2id. Raises ValueError for empty input."""
    if not plain_password:
        raise ValueError("Password must not be empty.")
    try:
        return get_password_hasher().hash(plain_password)
    except HashingError as exc:
        raise ValueError(f"Password hashing failed: {exc}") from exc


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return get_password_hasher().verify(password_hash, plain_password)
    except (InvalidHashError, VerificationError):
        return False


def check_password_needs_rehash(password_hash: str) -> bool:
    """Return True when the hash parameters are weaker than current settings."""
    if not password_hash:
        return False
    try:
        return get_password_hasher().check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


# ---------------------------------------------------------------------------
# JWT access tokens
# ---------------------------------------------------------------------------


def create_access_token(
    user_id: str,
    settings: Optional[Settings] = None,
    extra_claims: Optional[dict[str, Any]] = None,
) -> tuple[str, datetime]:
    """Create a signed JWT access token.

    Returns:
        Tuple of (token string, absolute expiry timestamp in UTC).
    """
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=cfg.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": uuid4().hex,
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, cfg.secret_key, algorithm=cfg.jwt_algorithm)
    return token, expires_at


def decode_access_token(token: str, settings: Optional[Settings] = None) -> dict[str, Any]:
    """Decode and validate a JWT access token.

    Raises:
        jwt.ExpiredSignatureError: the token has expired.
        jwt.InvalidTokenError: the token is malformed, wrongly signed, or of
            the wrong type.
    """
    cfg = settings or get_settings()
    payload = jwt.decode(token, cfg.secret_key, algorithms=[cfg.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Wrong token type.")
    return payload


# ---------------------------------------------------------------------------
# Refresh tokens (opaque)
# ---------------------------------------------------------------------------


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hex digest used to store refresh tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# One-time tokens (password reset, etc.)
# ---------------------------------------------------------------------------


def generate_one_time_token() -> str:
    """Generate a cryptographically random opaque one-time token."""
    return secrets.token_urlsafe(32)


def hash_one_time_token(token: str) -> str:
    """Return the SHA-256 hex digest of a one-time token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
