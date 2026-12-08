"""Account service: registration, login, activation, profile, password."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import (
    check_password_needs_rehash,
    hash_password,
    verify_password,
)
from app.models.user import ActivationStatus, User
from app.services.auth import token_service

logger = logging.getLogger(__name__)

ACTIVATION_TOKEN_DAYS = 7


def _now() -> datetime:
    """Return current UTC time."""
    return datetime.now(timezone.utc)


def _hash_activation_token(token: str) -> str:
    """Return the SHA-256 hash used to store activation tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_user_by_email(session: Session, email: str) -> Optional[User]:
    """Fetch a user by normalized (lowercased) e-mail."""
    return session.scalar(select(User).where(User.email == email.strip().lower()))


def register_user(
    session: Session,
    *,
    email: str,
    password: str,
    full_name: Optional[str] = None,
) -> tuple[User, Optional[str]]:
    """Register a new account.

    Returns:
        (user, activation_token) where activation_token is the one-time
        plaintext token when the activation policy requires it and None
        otherwise.

    Raises:
        ConflictError: the e-mail is already registered.
        ValueError: the password does not satisfy hashing requirements.
    """
    cfg = get_settings()
    normalized = email.strip().lower()
    if get_user_by_email(session, normalized) is not None:
        raise ConflictError("An account with this e-mail already exists.")

    hashed = hash_password(password)

    activation_required = cfg.account_activation_required
    user = User(
        email=normalized,
        hashed_password=hashed,
        full_name=full_name.strip() if full_name else None,
        is_active=not activation_required,
        activation_status=(
            ActivationStatus.PENDING.value if activation_required else ActivationStatus.ACTIVE.value
        ),
    )

    activation_token: Optional[str] = None
    if activation_required:
        activation_token = secrets.token_urlsafe(32)
        user.activation_token_hash = _hash_activation_token(activation_token)
        user.activation_expires_at = _now() + timedelta(days=ACTIVATION_TOKEN_DAYS)

    session.add(user)
    session.flush()
    logger.info("Registered new user account (activation_required=%s).", activation_required)
    return user, activation_token


def authenticate_user(session: Session, *, email: str, password: str) -> User:
    """Validate credentials and return the user.

    Raises:
        AuthorizationError: unknown e-mail, bad password, or inactive account.
    """
    cfg = get_settings()
    user = get_user_by_email(session, email)
    if user is None or user.hashed_password is None:
        # Uniform error prevents account enumeration.
        raise AuthorizationError("Invalid e-mail or password.")

    if not verify_password(password, user.hashed_password):
        raise AuthorizationError("Invalid e-mail or password.")

    if cfg.account_activation_required and user.activation_status != ActivationStatus.ACTIVE.value:
        raise AuthorizationError("Account activation is required before signing in.")

    if not user.is_active:
        raise AuthorizationError("Account is disabled.")

    if check_password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(password)

    return user


def activate_account(session: Session, *, token: str) -> User:
    """Activate a pending account with a one-time activation token."""
    token_hash = _hash_activation_token(token)
    user = session.scalar(
        select(User).where(User.activation_token_hash == token_hash)
    )
    if user is None:
        raise NotFoundError("Invalid or unknown activation token.")
    if user.activation_expires_at is not None and user.activation_expires_at < _now():
        raise AuthorizationError("Activation token has expired.")
    user.activation_token_hash = None
    user.activation_expires_at = None
    user.activation_status = ActivationStatus.ACTIVE.value
    user.is_active = True
    return user


def change_password(
    session: Session,
    user: User,
    *,
    current_password: str,
    new_password: str,
) -> None:
    """Change the account password after verifying the current one."""
    if user.hashed_password is None:
        raise ForbiddenError("This account has no local password set.")
    if not verify_password(current_password, user.hashed_password):
        raise AuthorizationError("Current password is incorrect.")
    user.hashed_password = hash_password(new_password)
    user.password_changed_at = _now()
    token_service.revoke_all_sessions(session, user.id)


def update_profile(session: Session, user: User, *, full_name: Optional[str]) -> User:
    """Update the user's profile fields."""
    user.full_name = full_name.strip() if full_name else None
    return user


def request_password_reset(session: Session, *, email: str) -> Optional[str]:
    """Issue a password-reset token if an active account exists for ``email``."""
    user = get_user_by_email(session, email)
    if user is None or not user.is_active:
        return None
    return token_service.issue_password_reset_token(session, user)


def reset_password(session: Session, *, reset_token: str, new_password: str) -> None:
    """Consume a one-time reset token, set the new password, and revoke sessions."""
    user = token_service.consume_password_reset_token(session, reset_token)
    user.hashed_password = hash_password(new_password)
    user.password_changed_at = _now()
    token_service.revoke_all_sessions(session, user.id)


def delete_account(session: Session, user: User, *, password: str) -> None:
    """Verify the account password, revoke all sessions, and delete the user."""
    if user.hashed_password is None:
        raise ForbiddenError("This account has no local password set.")
    if not verify_password(password, user.hashed_password):
        raise AuthorizationError("Current password is incorrect.")
    token_service.revoke_all_sessions(session, user.id)
    session.delete(user)
    session.flush()


def upsert_google_user(
    session: Session, *, subject: str, email: str, full_name: Optional[str]
) -> tuple[User, bool]:
    """Find-or-create the account for a Google OAuth subject.

    Returns:
        (user, created)
    """
    user = session.scalar(select(User).where(User.google_subject == subject))
    if user is not None:
        return user, False

    existing_by_email = get_user_by_email(session, email)
    if existing_by_email is not None:
        # Link the Google identity to the existing local account.
        existing_by_email.google_subject = subject
        return existing_by_email, False

    cfg = get_settings()
    user = User(
        email=email.strip().lower(),
        hashed_password=None,
        full_name=full_name,
        is_active=True,
        activation_status=ActivationStatus.ACTIVE.value,
        google_subject=subject,
    )
    if cfg.account_activation_required:
        # OAuth identities come pre-verified by Google.
        user.is_active = True
        user.activation_status = ActivationStatus.ACTIVE.value
    session.add(user)
    session.flush()
    return user, True
