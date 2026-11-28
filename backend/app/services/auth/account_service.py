
"""
Account management service for Trip Pilot AI.

Handles user profile retrieval, profile updates, and password changes.

Password changes invalidate all active refresh tokens belonging to
the user to prevent continued session renewal using old credentials.
"""

import logging

from datetime import datetime, timezone

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.schemas.auth import UserProfileUpdateRequest
from app.services.auth.token_service import (
    InvalidResetTokenError,
    issue_password_reset_token,
    revoke_all_refresh_tokens,
    validate_password_reset_token,
)


class AccountNotFoundError(Exception):
    """Raised when the requested account does not exist."""


class InvalidCurrentPasswordError(Exception):
    """Raised when the supplied current password is incorrect."""


class AccountServiceError(Exception):
    """Raised when an account operation fails unexpectedly."""


def get_user_profile(
    db: Session,
    user_id: int,
    logger: logging.Logger,
) -> User:
    """
    Retrieve a user profile using the user's database ID.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the requested user.
        logger: Logger instance for account operations.

    Returns:
        User: Retrieved user database record.

    Raises:
        AccountNotFoundError: If the user does not exist.
        AccountServiceError: If a database operation fails.
    """

    try:
        statement = select(User).where(User.id == user_id)

        user = db.scalar(statement)

        if user is None:
            raise AccountNotFoundError(
                "User account was not found."
            )

        return user

    except AccountNotFoundError:
        raise

    except SQLAlchemyError as exc:
        logger.exception(
            "Database error occurred while retrieving a user profile. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "User profile could not be retrieved."
        ) from exc


def update_user_profile(
    db: Session,
    user_id: int,
    update_data: UserProfileUpdateRequest,
    logger: logging.Logger,
) -> User:
    """
    Update the permitted profile fields of an existing user.

    Only fields explicitly provided by the request are modified.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the user.
        update_data: Validated profile-update request.
        logger: Logger instance for account operations.

    Returns:
        User: Updated user profile.

    Raises:
        AccountNotFoundError: If the user does not exist.
        ValueError: If the update request contains no valid changes.
        AccountServiceError: If the database operation fails.
    """

    update_data.validate_update_fields()

    provided_fields = update_data.model_fields_set

    if "full_name" in provided_fields:
        if update_data.full_name is None:
            raise ValueError("Full name cannot be null.")

    try:
        user = db.get(User, user_id)

        if user is None:
            raise AccountNotFoundError(
                "User account was not found."
            )

        if "full_name" in provided_fields:
            user.full_name = update_data.full_name

        db.commit()
        db.refresh(user)

        logger.info(
            "User profile updated successfully. User ID: %s",
            user_id,
        )

        return user

    except AccountNotFoundError:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while updating a user profile. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "User profile could not be updated."
        ) from exc


def change_user_password(
    db: Session,
    user_id: int,
    current_password: str,
    new_password: str,
    password_hasher: PasswordHasher,
    logger: logging.Logger,
) -> None:
    """
    Change the password of an existing user.

    Verifies the current password before replacing the stored hash.
    After a successful password change, all active refresh tokens
    belonging to the user are revoked.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the user.
        current_password: Existing plaintext password.
        new_password: New plaintext password.
        password_hasher: Configured Argon2 password hasher.
        logger: Logger instance for account operations.

    Raises:
        AccountNotFoundError: If the user does not exist.
        InvalidCurrentPasswordError: If the current password is incorrect.
        ValueError: If the new password is empty or unchanged.
        AccountServiceError: If the database operation fails.
    """

    if not current_password:
        raise ValueError("Current password cannot be empty.")

    if not new_password:
        raise ValueError("New password cannot be empty.")

    if current_password == new_password:
        raise ValueError(
            "The new password must differ from the current password."
        )

    try:
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if user is None:
            raise AccountNotFoundError(
                "User account was not found."
            )

        password_matches = verify_password(
            password=current_password,
            hashed_password=user.hashed_password,
            password_hasher=password_hasher,
        )

        if not password_matches:
            raise InvalidCurrentPasswordError(
                "The current password is incorrect."
            )

        new_password_hash = hash_password(
            password=new_password,
            password_hasher=password_hasher,
        )

        user.hashed_password = new_password_hash

        db.flush()

        revoke_all_refresh_tokens(
            db=db,
            user_id=user_id,
            logger=logger,
            commit=False,
        )

        db.commit()

        logger.info(
            "Password changed successfully. User ID: %s",
            user_id,
        )

    except (
        AccountNotFoundError,
        InvalidCurrentPasswordError,
        ValueError,
    ):
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while changing a user password. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "Password could not be changed due to a database error."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred while changing a user password. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "Password change could not be completed."
        ) from exc


def request_password_reset(
    db: Session,
    email: str,
    settings: Settings,
    logger: logging.Logger,
) -> str | None:
    """
    Issue a one-time password-reset token for an account email.

    The response is deliberately uniform for unknown email addresses so
    that account existence cannot be inferred from this endpoint.

    Args:
        db: Active SQLAlchemy database session.
        email: Email address submitted by the client.
        settings: Validated application settings.
        logger: Logger instance for account operations.

    Returns:
        str | None: The encoded reset token, or None when the email is
            not registered.

    Raises:
        AccountServiceError: If a database operation fails.
    """

    normalized_email = str(email).strip().lower()

    try:
        user = db.scalar(
            select(User).where(User.email == normalized_email)
        )

        if user is None:
            logger.warning(
                "Password reset requested for an unregistered email "
                "address."
            )

            return None

        reset_token = issue_password_reset_token(
            db=db,
            user=user,
            settings=settings,
            logger=logger,
        )

        db.commit()

        return reset_token

    except AccountServiceError:
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while requesting a password reset."
        )

        raise AccountServiceError(
            "Password reset could not be requested."
        ) from exc


def reset_user_password(
    db: Session,
    presented_reset_token: str,
    new_password: str,
    password_hasher: PasswordHasher,
    settings: Settings,
    logger: logging.Logger,
) -> None:
    """
    Replace a user's password using a one-time password-reset token.

    The reset token is validated and marked as used, the stored password
    hash is replaced, and every active refresh token belonging to the
    user is revoked. All of this commits as a single transaction.

    Args:
        db: Active SQLAlchemy database session.
        presented_reset_token: Password-reset JWT supplied by the client.
        new_password: Replacement plaintext password.
        password_hasher: Configured Argon2 password hasher.
        settings: Validated application settings.
        logger: Logger instance for account operations.

    Raises:
        InvalidResetTokenError: If the reset token is invalid, expired,
            already used, or unavailable to its account.
        ValueError: If the new password is empty.
        AccountServiceError: If a database operation fails.
    """

    if not new_password:
        raise ValueError("New password cannot be empty.")

    try:
        reset_record = validate_password_reset_token(
            db=db,
            presented_reset_token=presented_reset_token,
            settings=settings,
            logger=logger,
        )

        user = db.get(User, reset_record.user_id)

        if user is None or not user.is_active:
            raise InvalidResetTokenError(
                "The account associated with this token is unavailable."
            )

        user.hashed_password = hash_password(
            password=new_password,
            password_hasher=password_hasher,
        )

        reset_record.used_at = datetime.now(timezone.utc)

        db.flush()

        revoke_all_refresh_tokens(
            db=db,
            user_id=reset_record.user_id,
            logger=logger,
            commit=False,
        )

        db.commit()

        logger.info(
            "Password reset completed using a reset token. User ID: %s",
            reset_record.user_id,
        )

    except InvalidResetTokenError:
        if db.in_transaction():
            db.rollback()

        raise

    except ValueError as exc:
        db.rollback()

        raise

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while resetting a password with a "
            "reset token."
        )

        raise AccountServiceError(
            "Password could not be reset due to a database error."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred while resetting a password with "
            "a reset token."
        )

        raise AccountServiceError(
            "Password reset could not be completed."
        ) from exc


def delete_user_account(
    db: Session,
    user_id: int,
    password: str,
    password_hasher: PasswordHasher,
    logger: logging.Logger,
) -> None:
    """
    Permanently delete an existing user account.

    Requires confirmation with the account's current password. All
    refresh tokens and password-reset tokens belonging to the user are
    removed through database cascade rules.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the user.
        password: Current plaintext password for confirmation.
        password_hasher: Configured Argon2 password hasher.
        logger: Logger instance for account operations.

    Raises:
        AccountNotFoundError: If the user does not exist.
        InvalidCurrentPasswordError: If the confirmation password is
            incorrect.
        ValueError: If the confirmation password is empty.
        AccountServiceError: If the database operation fails.
    """

    if not password:
        raise ValueError("Password confirmation cannot be empty.")

    try:
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if user is None:
            raise AccountNotFoundError(
                "User account was not found."
            )

        password_matches = verify_password(
            password=password,
            hashed_password=user.hashed_password,
            password_hasher=password_hasher,
        )

        if not password_matches:
            raise InvalidCurrentPasswordError(
                "The password is incorrect."
            )

        db.delete(user)
        db.commit()

        logger.info(
            "User account deleted permanently. User ID: %s",
            user_id,
        )

    except (
        AccountNotFoundError,
        InvalidCurrentPasswordError,
        ValueError,
    ):
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while deleting a user account. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "User account could not be deleted due to a database error."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred while deleting a user account. "
            "User ID: %s",
            user_id,
        )

        raise AccountServiceError(
            "User account could not be deleted."
        ) from exc
