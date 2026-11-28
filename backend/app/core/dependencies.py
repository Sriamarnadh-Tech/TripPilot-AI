
"""
Shared FastAPI dependencies for Trip Pilot AI.

Provides reusable dependencies for database sessions, application
settings, password hashing, logging, and authenticated-user retrieval.
"""

import logging
from collections.abc import Generator

from argon2 import PasswordHasher, Type
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_jwt_token
from app.db.database import get_db
from app.models.user import User


bearer_scheme = HTTPBearer(auto_error=False)


def get_database_session() -> Generator[Session, None, None]:
    """
    Provide a database session to a FastAPI request.

    Yields:
        Session: Active SQLAlchemy database session.
    """

    yield from get_db()


def get_application_settings() -> Settings:
    """
    Provide validated application settings.

    Returns:
        Settings: Application configuration.
    """

    return get_settings()


def get_password_hasher(
    settings: Settings = Depends(get_application_settings),
) -> PasswordHasher:
    """
    Construct an explicitly configured Argon2id password hasher.

    All hashing parameters are obtained from validated application
    settings rather than relying on implicit library defaults.

    Args:
        settings: Validated application settings.

    Returns:
        PasswordHasher: Configured Argon2id password hasher.
    """

    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
        hash_len=settings.argon2_hash_length,
        salt_len=settings.argon2_salt_length,
        type=Type.ID,
    )


def get_application_logger() -> logging.Logger:
    """
    Provide the application logger.

    Returns:
        logging.Logger: Application logger.
    """

    return logging.getLogger("trip_pilot_ai")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_database_session),
    settings: Settings = Depends(get_application_settings),
) -> User:
    """
    Validate an access token and retrieve the authenticated user.

    Args:
        credentials: HTTP Bearer credentials supplied by the client.
        db: Active database session.
        settings: Validated application settings.

    Returns:
        User: Authenticated active user.

    Raises:
        HTTPException: If credentials are missing, invalid, expired,
            or associated with an unavailable account.
    """

    authentication_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise authentication_error

    try:
        claims = decode_jwt_token(
            token=credentials.credentials,
            secret_key=settings.jwt_secret_key.get_secret_value(),
            algorithm=settings.jwt_algorithm,
            expected_token_type="access",
        )

        user_id = int(claims["sub"])

        if user_id <= 0:
            raise ValueError("Invalid user identifier.")

    except (ValueError, TypeError, KeyError):
        raise authentication_error from None

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise authentication_error

    return user
