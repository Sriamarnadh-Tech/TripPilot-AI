
"""
User registration service for Trip Pilot AI.

Handles new user registration, duplicate email checks, password hashing,
and database persistence.

This module does not define account activation policy. The caller must
explicitly supply the is_active value.
"""

import logging

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User
from app.schemas.auth import UserRegisterRequest


class UserAlreadyExistsError(Exception):
    """Raised when registration is attempted with an existing email."""


class RegistrationError(Exception):
    """Raised when user registration fails unexpectedly."""


def register_user(
    db: Session,
    registration_data: UserRegisterRequest,
    password_hasher: PasswordHasher,
    is_active: bool,
    logger: logging.Logger,
) -> User:
    """
    Register a new Trip Pilot AI user.

    Checks whether the email address is already registered, hashes the
    supplied password, and persists the new user in the database.

    The database transaction is committed only after the user has been
    successfully inserted.

    Args:
        db: Active SQLAlchemy database session.
        registration_data: Validated registration request.
        password_hasher: Configured Argon2 password hasher.
        is_active: Account activation state supplied by the caller.
        logger: Logger instance for registration events.

    Returns:
        User: The newly created database user.

    Raises:
        UserAlreadyExistsError: If the email address is already registered.
        RegistrationError: If registration fails due to a database error.
        ValueError: If required input values are invalid.
    """

    normalized_email = str(registration_data.email).strip().lower()

    if not normalized_email:
        raise ValueError("Email address cannot be empty.")

    if not isinstance(is_active, bool):
        raise ValueError("Account activation state must be a boolean.")

    existing_user_statement = select(User.id).where(
        User.email == normalized_email
    )

    try:
        existing_user_id = db.scalar(existing_user_statement)

        if existing_user_id is not None:
            raise UserAlreadyExistsError(
                "An account with this email address already exists."
            )

        hashed_password = hash_password(
            password=registration_data.password.get_secret_value(),
            password_hasher=password_hasher,
        )

        new_user = User(
            full_name=registration_data.full_name,
            email=normalized_email,
            hashed_password=hashed_password,
            is_active=is_active,
        )

        db.add(new_user)
        db.flush()
        db.commit()
        db.refresh(new_user)

        logger.info(
            "User registration completed successfully. User ID: %s",
            new_user.id,
        )

        return new_user

    except UserAlreadyExistsError:
        db.rollback()
        raise

    except IntegrityError as exc:
        db.rollback()

        conflicting_user_id = db.scalar(
            select(User.id).where(User.email == normalized_email)
        )

        if conflicting_user_id is not None:
            logger.warning(
                "Registration rejected because the email is already registered."
            )
            raise UserAlreadyExistsError(
                "An account with this email address already exists."
            ) from exc

        logger.exception(
            "Database constraint conflict occurred during user registration."
        )

        raise RegistrationError(
            "Registration could not be completed due to a database conflict."
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred during user registration."
        )

        raise RegistrationError(
            "Registration could not be completed due to a database error."
        ) from exc

    except Exception:
        db.rollback()

        logger.exception(
            "Unexpected error occurred during user registration."
        )

        raise
