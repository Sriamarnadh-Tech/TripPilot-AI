
"""
User authentication service for Trip Pilot AI.

Handles login credential verification and account-status checks.

JWT generation, refresh-token management, and token revocation are
handled separately by the token service.
"""

import logging

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models.user import User
from app.schemas.auth import UserLoginRequest


class InvalidCredentialsError(Exception):
    """Raised when the supplied login credentials are incorrect."""


class InactiveAccountError(Exception):
    """Raised when an inactive account attempts to authenticate."""


class AuthenticationError(Exception):
    """Raised when authentication fails due to an internal error."""


def authenticate_user(
    db: Session,
    login_data: UserLoginRequest,
    password_hasher: PasswordHasher,
    logger: logging.Logger,
) -> User:
    """
    Authenticate a user using their email address and password.

    Retrieves the account using its normalized email address, verifies
    the supplied password against the stored Argon2 hash, and checks
    whether the account is active.

    This function does not generate or return authentication tokens.

    Args:
        db: Active SQLAlchemy database session.
        login_data: Validated login request.
        password_hasher: Configured Argon2 password hasher.
        logger: Logger instance for authentication events.

    Returns:
        User: The authenticated active user.

    Raises:
        InvalidCredentialsError: If the email or password is incorrect.
        InactiveAccountError: If the credentials are valid but the account
            is inactive.
        AuthenticationError: If a database operation fails.
    """

    normalized_email = str(login_data.email).strip().lower()
    supplied_password = login_data.password.get_secret_value()

    try:
        statement = select(User).where(
            User.email == normalized_email
        )

        user = db.scalar(statement)

        if user is None:
            logger.warning(
                "Authentication failed because the supplied credentials "
                "were invalid."
            )
            raise InvalidCredentialsError(
                "Invalid email address or password."
            )

        password_matches = verify_password(
            password=supplied_password,
            hashed_password=user.hashed_password,
            password_hasher=password_hasher,
        )

        if not password_matches:
            logger.warning(
                "Authentication failed because the supplied credentials "
                "were invalid. User ID: %s",
                user.id,
            )
            raise InvalidCredentialsError(
                "Invalid email address or password."
            )

        if not user.is_active:
            logger.warning(
                "Authentication rejected for an inactive account. "
                "User ID: %s",
                user.id,
            )
            raise InactiveAccountError(
                "This account is currently inactive."
            )

        logger.info(
            "User authentication completed successfully. User ID: %s",
            user.id,
        )

        return user

    except (
        InvalidCredentialsError,
        InactiveAccountError,
    ):
        raise

    except SQLAlchemyError as exc:
        logger.exception(
            "Database error occurred during user authentication."
        )

        raise AuthenticationError(
            "Authentication could not be completed due to a database error."
        ) from exc
