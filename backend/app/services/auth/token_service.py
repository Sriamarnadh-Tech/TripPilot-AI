"""Refresh-token lifecycle: issuance, rotation, reuse detection, revocation.

Security model
--------------
- Tokens are opaque 48-byte urlsafe strings; only SHA-256 hashes are stored.
- Every login starts a *family* (``family_id``). Rotation mints a new token in
  the same family and marks the old row ``used_at``.
- Presenting a token that was already rotated is evidence of theft: the whole
  family is revoked immediately (reuse detection).
- Logout revokes one token; logout-all revokes every active family of a user.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.security import (
    create_access_token,
    generate_one_time_token,
    generate_refresh_token,
    hash_one_time_token,
    hash_refresh_token,
)
from app.models.password_reset_token import PasswordResetToken
from app.models.refresh_token import RefreshToken
from app.models.user import User

logger = logging.getLogger(__name__)


def _now() -> datetime:
    """Return current UTC time."""
    return datetime.now(timezone.utc)


def issue_token_pair(
    session: Session,
    user: User,
    *,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
    family_id: Optional[object] = None,
) -> tuple[str, str, datetime]:
    """Issue a new access token plus a fresh refresh-token family.

    Returns:
        (access_token, refresh_token, access_expires_at)
    """
    cfg = get_settings()
    access_token, access_expires = create_access_token(str(user.id), cfg)
    refresh_plain = generate_refresh_token()
    family = family_id or uuid4()
    row = RefreshToken(
        user_id=user.id,
        family_id=family,
        token_hash=hash_refresh_token(refresh_plain),
        expires_at=_now() + timedelta(days=cfg.refresh_token_expire_days),
        user_agent=user_agent[:512] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
    )
    session.add(row)
    session.flush()
    return access_token, refresh_plain, access_expires


def rotate_refresh_token(
    session: Session,
    presented_token: str,
    *,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> tuple[User, str, str, datetime]:
    """Rotate a refresh token, enforcing reuse detection.

    Returns:
        (user, new_access_token, new_refresh_token, access_expires_at)

    Raises:
        AuthorizationError: the token is unknown, expired, revoked, or was
            already used (in which case its whole family is revoked first).
    """
    token_hash = hash_refresh_token(presented_token)
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))

    if row is None:
        raise AuthorizationError("Invalid refresh token.")

    if row.is_used:
        # Reuse detected: revoke the entire family to stop the attacker.
        # The revocation MUST survive even though this request fails, so it is
        # committed in its own transaction before raising.
        session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == row.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=_now())
        )
        session.commit()
        logger.warning(
            "Refresh-token reuse detected for family %s; family revoked.",
            row.family_id,
        )
        raise AuthorizationError("Refresh-token reuse detected. All sessions were revoked.")

    if row.is_revoked:
        raise AuthorizationError("Refresh token has been revoked.")

    if row.is_expired:
        raise AuthorizationError("Refresh token has expired.")

    user = session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AuthorizationError("Account is not active.")

    # Rotate: mark old token used, issue a new one in the same family.
    row.used_at = _now()
    new_access, new_refresh, access_expires = issue_token_pair(
        session,
        user,
        user_agent=user_agent,
        ip_address=ip_address,
        family_id=row.family_id,
    )
    return user, new_access, new_refresh, access_expires


def revoke_refresh_token(session: Session, presented_token: str) -> bool:
    """Revoke a single refresh token (logout). Returns True when revoked."""
    token_hash = hash_refresh_token(presented_token)
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is None or row.is_revoked:
        return False
    row.revoked_at = _now()
    return True


def revoke_all_sessions(session: Session, user_id: object) -> int:
    """Revoke every active refresh token of a user. Returns the count."""
    result = session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return int(result.rowcount or 0)


def revoke_family(session: Session, family_id: object) -> int:
    """Revoke every token in a rotation family."""
    result = session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return int(result.rowcount or 0)


def list_active_sessions(session: Session, user_id: object) -> list[RefreshToken]:
    """Return active (unrevoked, unused, unexpired) refresh-token sessions for a user."""
    now = _now()
    rows = session.scalars(
        select(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.used_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .order_by(RefreshToken.created_at.desc())
    )
    return list(rows)


def revoke_session_by_id(session: Session, *, session_id: str, user_id: object) -> None:
    """Revoke one active refresh-token session owned by ``user_id``."""
    try:
        parsed_id = UUID(session_id)
    except ValueError as exc:
        raise NotFoundError("Session not found.") from exc

    row = session.scalar(
        select(RefreshToken).where(
            RefreshToken.id == parsed_id,
            RefreshToken.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("Session not found.")
    if row.revoked_at is None:
        row.revoked_at = _now()


def issue_password_reset_token(session: Session, user: User) -> str:
    """Issue and persist a one-time password-reset token for ``user``."""
    cfg = get_settings()
    plain_token = generate_one_time_token()
    row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_one_time_token(plain_token),
        expires_at=_now() + timedelta(minutes=cfg.reset_token_expire_minutes),
    )
    session.add(row)
    session.flush()
    return plain_token


def consume_password_reset_token(session: Session, token: str) -> User:
    """Validate and consume a one-time password-reset token, returning its user."""
    token_hash = hash_one_time_token(token)
    row = session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if row is None:
        raise AuthorizationError("Invalid or expired password-reset token.")
    if row.is_used:
        raise AuthorizationError("Password-reset token has already been used.")
    if row.is_expired:
        raise AuthorizationError("Password-reset token has expired.")

    user = session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AuthorizationError("Account is not active.")

    row.used_at = _now()
    return user
