
"""
Token management service for Trip Pilot AI.

Handles JWT access-token generation, refresh-token persistence,
refresh-token rotation, revocation, and reuse detection.

Raw refresh tokens are never stored in the database. Only their JWT
identifiers (JTIs), ownership, family identifiers, and lifecycle
timestamps are persisted.
"""

import logging

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    create_jwt_token,
    create_refresh_token,
    decode_jwt_token,
)
from app.models.password_reset_token import PasswordResetToken
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import TokenResponse


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token is invalid or cannot be used."""


class InvalidResetTokenError(Exception):
    """Raised when a password-reset token is invalid or cannot be used."""


class RefreshTokenReuseError(Exception):
    """Raised when an already-used refresh token is presented again."""


class TokenServiceError(Exception):
    """Raised when token management fails unexpectedly."""


def _get_jwt_secret(settings: Settings) -> str:
    """
    Retrieve the configured JWT signing secret.

    Args:
        settings: Validated application settings.

    Returns:
        str: JWT signing secret.
    """

    return settings.jwt_secret_key.get_secret_value()


def _create_token_pair(
    db: Session,
    user: User,
    settings: Settings,
    token_family_id: UUID,
) -> TokenResponse:
    """
    Generate an access token and persist its corresponding refresh token.

    This internal function does not commit the database transaction.
    The calling public function controls transaction completion.

    Args:
        db: Active SQLAlchemy database session.
        user: User receiving the tokens.
        settings: Validated application settings.
        token_family_id: Identifier shared by refresh tokens in one family.

    Returns:
        TokenResponse: Generated access and refresh tokens.
    """

    jwt_secret = _get_jwt_secret(settings)

    access_expiration = timedelta(
        minutes=settings.access_token_expire_minutes
    )

    refresh_expiration = timedelta(
        days=settings.refresh_token_expire_days
    )

    access_token = create_access_token(
        subject=str(user.id),
        secret_key=jwt_secret,
        algorithm=settings.jwt_algorithm,
        expires_delta=access_expiration,
    )

    refresh_token = create_refresh_token(
        subject=str(user.id),
        secret_key=jwt_secret,
        algorithm=settings.jwt_algorithm,
        expires_delta=refresh_expiration,
    )

    refresh_claims = decode_jwt_token(
        token=refresh_token,
        secret_key=jwt_secret,
        algorithm=settings.jwt_algorithm,
        expected_token_type="refresh",
    )

    refresh_jti = refresh_claims["jti"]

    expires_at = datetime.fromtimestamp(
        refresh_claims["exp"],
        tz=timezone.utc,
    )

    refresh_record = RefreshToken(
        user_id=user.id,
        jti=refresh_jti,
        token_family_id=token_family_id,
        expires_at=expires_at,
    )

    db.add(refresh_record)
    db.flush()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=int(access_expiration.total_seconds()),
    )


def create_token_pair(
    db: Session,
    user: User,
    settings: Settings,
    logger: logging.Logger,
) -> TokenResponse:
    """
    Create an initial access-token and refresh-token pair.

    A new token family is created for each authentication session.

    Args:
        db: Active SQLAlchemy database session.
        user: Authenticated user receiving the tokens.
        settings: Validated application settings.
        logger: Logger instance for token events.

    Returns:
        TokenResponse: Generated authentication tokens.

    Raises:
        TokenServiceError: If token generation or persistence fails.
    """

    if not user.is_active:
        raise ValueError("Inactive users cannot receive authentication tokens.")

    token_family_id = uuid4()

    try:
        token_response = _create_token_pair(
            db=db,
            user=user,
            settings=settings,
            token_family_id=token_family_id,
        )

        db.commit()

        logger.info(
            "Authentication token pair created. User ID: %s",
            user.id,
        )

        return token_response

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Failed to create authentication tokens. User ID: %s",
            user.id,
        )

        raise TokenServiceError(
            "Authentication tokens could not be created."
        ) from exc


def rotate_refresh_token(
    db: Session,
    presented_refresh_token: str,
    settings: Settings,
    logger: logging.Logger,
) -> TokenResponse:
    """
    Validate and rotate a refresh token.

    The presented token is validated, its database record is locked,
    and a replacement token pair is generated.

    The replacement refresh token belongs to the same token family.
    Reuse of a previously rotated token revokes the entire family.

    Args:
        db: Active SQLAlchemy database session.
        presented_refresh_token: Refresh JWT supplied by the client.
        settings: Validated application settings.
        logger: Logger instance for token events.

    Returns:
        TokenResponse: Newly generated authentication tokens.

    Raises:
        InvalidRefreshTokenError: If the refresh token is invalid,
            expired, revoked, or does not belong to an active user.
        RefreshTokenReuseError: If a previously rotated token is reused.
        TokenServiceError: If token rotation fails unexpectedly.
    """

    try:
        claims = decode_jwt_token(
            token=presented_refresh_token,
            secret_key=_get_jwt_secret(settings),
            algorithm=settings.jwt_algorithm,
            expected_token_type="refresh",
        )

        user_id = int(claims["sub"])
        token_jti = claims["jti"]

        token_statement = (
            select(RefreshToken)
            .where(RefreshToken.jti == token_jti)
            .with_for_update()
        )

        stored_token = db.scalar(token_statement)

        if stored_token is None:
            raise InvalidRefreshTokenError(
                "Refresh token is not recognized."
            )

        if stored_token.revoked_at is not None:
            if stored_token.replaced_by_jti is not None:
                db.execute(
                    update(RefreshToken)
                    .where(
                        RefreshToken.token_family_id
                        == stored_token.token_family_id
                    )
                    .where(RefreshToken.revoked_at.is_(None))
                    .values(
                        revoked_at=datetime.now(timezone.utc)
                    )
                )

                db.commit()

                logger.warning(
                    "Refresh-token reuse detected. User ID: %s",
                    stored_token.user_id,
                )

                raise RefreshTokenReuseError(
                    "Refresh-token reuse detected. "
                    "The token family has been revoked."
                )

            raise InvalidRefreshTokenError(
                "Refresh token has already been revoked."
            )

        if stored_token.user_id != user_id:
            raise InvalidRefreshTokenError(
                "Refresh token ownership validation failed."
            )

        current_time = datetime.now(timezone.utc)

        token_expiration = stored_token.expires_at

        if token_expiration.tzinfo is None:
            token_expiration = token_expiration.replace(
                tzinfo=timezone.utc
            )

        if token_expiration <= current_time:
            raise InvalidRefreshTokenError(
                "Refresh token has expired."
            )

        user = db.get(User, user_id)

        if user is None or not user.is_active:
            raise InvalidRefreshTokenError(
                "The account associated with this token is unavailable."
            )

        replacement_tokens = _create_token_pair(
            db=db,
            user=user,
            settings=settings,
            token_family_id=stored_token.token_family_id,
        )

        replacement_claims = decode_jwt_token(
            token=replacement_tokens.refresh_token,
            secret_key=_get_jwt_secret(settings),
            algorithm=settings.jwt_algorithm,
            expected_token_type="refresh",
        )

        stored_token.revoked_at = current_time
        stored_token.replaced_by_jti = replacement_claims["jti"]

        db.commit()

        logger.info(
            "Refresh token rotated successfully. User ID: %s",
            user.id,
        )

        return replacement_tokens

    except (
        InvalidRefreshTokenError,
        RefreshTokenReuseError,
    ):
        if db.in_transaction():
            db.rollback()

        raise

    except ValueError as exc:
        db.rollback()

        raise InvalidRefreshTokenError(
            "Refresh token is invalid or expired."
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred during refresh-token rotation."
        )

        raise TokenServiceError(
            "Refresh token rotation could not be completed."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred during refresh-token rotation."
        )

        raise TokenServiceError(
            "Refresh token rotation failed."
        ) from exc


def revoke_refresh_token(
    db: Session,
    presented_refresh_token: str,
    settings: Settings,
    logger: logging.Logger,
) -> None:
    """
    Revoke a refresh token supplied by the client.

    Args:
        db: Active SQLAlchemy database session.
        presented_refresh_token: Refresh JWT to revoke.
        settings: Validated application settings.
        logger: Logger instance for token events.

    Raises:
        InvalidRefreshTokenError: If the supplied token is invalid
            or is not a refresh token.
        TokenServiceError: If revocation fails unexpectedly.
    """

    try:
        claims = decode_jwt_token(
            token=presented_refresh_token,
            secret_key=_get_jwt_secret(settings),
            algorithm=settings.jwt_algorithm,
            expected_token_type="refresh",
        )

        stored_token = db.scalar(
            select(RefreshToken).where(
                RefreshToken.jti == claims["jti"]
            )
        )

        if stored_token is None:
            raise InvalidRefreshTokenError(
                "Refresh token is not recognized."
            )

        if stored_token.user_id != int(claims["sub"]):
            raise InvalidRefreshTokenError(
                "Refresh token ownership validation failed."
            )

        if stored_token.revoked_at is not None:
            return

        stored_token.revoked_at = datetime.now(timezone.utc)

        db.commit()

        logger.info(
            "Refresh token revoked successfully. User ID: %s",
            stored_token.user_id,
        )

    except InvalidRefreshTokenError:
        if db.in_transaction():
            db.rollback()

        raise

    except ValueError as exc:
        db.rollback()

        raise InvalidRefreshTokenError(
            "Refresh token is invalid or expired."
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred during refresh-token revocation."
        )

        raise TokenServiceError(
            "Refresh token could not be revoked."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred during refresh-token revocation."
        )

        raise TokenServiceError(
            "Refresh token revocation failed."
        ) from exc


def revoke_all_refresh_tokens(
    db: Session,
    user_id: int,
    logger: logging.Logger,
    commit: bool = True,
) -> int:
    """
    Revoke every active refresh token belonging to a user.

    Useful when a user changes their password or when an account
    requires session invalidation.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the user.
        logger: Logger instance for token events.
        commit: When True, commit immediately. Callers that compose
            this operation with other changes may pass False and commit
            the surrounding transaction themselves.

    Returns:
        int: Number of refresh-token records revoked.

    Raises:
        TokenServiceError: If the database operation fails.
    """

    try:
        current_time = datetime.now(timezone.utc)

        result = db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id)
            .where(RefreshToken.revoked_at.is_(None))
            .values(revoked_at=current_time)
        )

        revoked_count = result.rowcount

        if commit:
            db.commit()

        logger.info(
            "All active refresh tokens revoked. User ID: %s, Count: %s",
            user_id,
            revoked_count,
        )

        return revoked_count

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while revoking all user tokens. "
            "User ID: %s",
            user_id,
        )

        raise TokenServiceError(
            "User refresh tokens could not be revoked."
        ) from exc


def list_active_refresh_tokens(
    db: Session,
    user_id: int,
) -> list[RefreshToken]:
    """
    List all usable refresh-token sessions belonging to a user.

    A session is usable when it has not been revoked and has not
    expired. Results are ordered by creation time, newest first.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the user.

    Returns:
        list[RefreshToken]: Active refresh-token records.
    """

    current_time = datetime.now(timezone.utc)

    statement = (
        select(RefreshToken)
        .where(RefreshToken.user_id == user_id)
        .where(RefreshToken.revoked_at.is_(None))
        .where(RefreshToken.expires_at > current_time)
        .order_by(RefreshToken.created_at.desc())
    )

    return list(db.scalars(statement))


def revoke_refresh_token_by_id(
    db: Session,
    user_id: int,
    refresh_token_record_id: int,
    logger: logging.Logger,
) -> bool:
    """
    Revoke one refresh-token session by its database identifier.

    Revocation is restricted to records owned by the supplied user.

    Args:
        db: Active SQLAlchemy database session.
        user_id: Database identifier of the owning user.
        refresh_token_record_id: Identifier of the session record.
        logger: Logger instance for token events.

    Returns:
        bool: True when the session was found (revoked now or earlier),
            False when no matching record exists for this user.
    """

    try:
        stored_token = db.scalar(
            select(RefreshToken)
            .where(RefreshToken.id == refresh_token_record_id)
            .where(RefreshToken.user_id == user_id)
        )

        if stored_token is None:
            return False

        if stored_token.revoked_at is not None:
            return True

        stored_token.revoked_at = datetime.now(timezone.utc)

        db.commit()

        logger.info(
            "Refresh-token session revoked by identifier. "
            "User ID: %s, Record ID: %s",
            user_id,
            refresh_token_record_id,
        )

        return True

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while revoking a session by "
            "identifier. User ID: %s",
            user_id,
        )

        raise TokenServiceError(
            "Session could not be revoked."
        ) from exc


def issue_password_reset_token(
    db: Session,
    user: User,
    settings: Settings,
    logger: logging.Logger,
) -> str:
    """
    Generate and persist a one-time password-reset token.

    The token is a short-lived JWT of type "reset". Only its database
    identifier (JTI) and lifecycle information are persisted.

    This function does not commit the database transaction. The caller
    controls transaction completion.

    Args:
        db: Active SQLAlchemy database session.
        user: User requesting the password reset.
        settings: Validated application settings.
        logger: Logger instance for token events.

    Returns:
        str: Encoded password-reset JWT.

    Raises:
        TokenServiceError: If token generation or persistence fails.
    """

    try:
        jwt_secret = _get_jwt_secret(settings)

        reset_expiration = timedelta(
            minutes=settings.reset_token_expire_minutes
        )

        reset_token = create_jwt_token(
            subject=str(user.id),
            token_type="reset",
            secret_key=jwt_secret,
            algorithm=settings.jwt_algorithm,
            expires_delta=reset_expiration,
        )

        reset_claims = decode_jwt_token(
            token=reset_token,
            secret_key=jwt_secret,
            algorithm=settings.jwt_algorithm,
            expected_token_type="reset",
        )

        expires_at = datetime.fromtimestamp(
            reset_claims["exp"],
            tz=timezone.utc,
        )

        reset_record = PasswordResetToken(
            user_id=user.id,
            jti=reset_claims["jti"],
            expires_at=expires_at,
        )

        db.add(reset_record)
        db.flush()

        logger.info(
            "Password-reset token issued. User ID: %s",
            user.id,
        )

        return reset_token

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred while issuing a password-reset "
            "token. User ID: %s",
            user.id,
        )

        raise TokenServiceError(
            "Password-reset token could not be created."
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error occurred while issuing a password-reset "
            "token. User ID: %s",
            user.id,
        )

        raise TokenServiceError(
            "Password-reset token could not be created."
        ) from exc


def validate_password_reset_token(
    db: Session,
    presented_reset_token: str,
    settings: Settings,
    logger: logging.Logger,
) -> PasswordResetToken:
    """
    Validate a presented password-reset token and lock its record.

    Verifies the JWT signature, type, and expiration, then checks the
    corresponding database record exists and has not been used.

    Args:
        db: Active SQLAlchemy database session.
        presented_reset_token: Password-reset JWT supplied by the client.
        settings: Validated application settings.
        logger: Logger instance for token events.

    Returns:
        PasswordResetToken: The locked, unused reset-token record.

    Raises:
        InvalidResetTokenError: If the token is invalid, unknown,
            expired, or already used.
        TokenServiceError: If validation fails unexpectedly.
    """

    try:
        claims = decode_jwt_token(
            token=presented_reset_token,
            secret_key=_get_jwt_secret(settings),
            algorithm=settings.jwt_algorithm,
            expected_token_type="reset",
        )

    except ValueError as exc:
        logger.warning(
            "Password-reset token rejected because it is invalid or "
            "expired."
        )

        raise InvalidResetTokenError(
            "Password-reset token is invalid or expired."
        ) from exc

    try:
        reset_record = db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.jti == claims["jti"])
            .with_for_update()
        )

        if reset_record is None:
            raise InvalidResetTokenError(
                "Password-reset token is not recognized."
            )

        if reset_record.used_at is not None:
            raise InvalidResetTokenError(
                "Password-reset token has already been used."
            )

        record_expiration = reset_record.expires_at

        if record_expiration.tzinfo is None:
            record_expiration = record_expiration.replace(
                tzinfo=timezone.utc
            )

        if record_expiration <= datetime.now(timezone.utc):
            raise InvalidResetTokenError(
                "Password-reset token has expired."
            )

        if reset_record.user_id != int(claims["sub"]):
            raise InvalidResetTokenError(
                "Password-reset token ownership validation failed."
            )

        return reset_record

    except SQLAlchemyError as exc:
        db.rollback()

        logger.exception(
            "Database error occurred during password-reset token "
            "validation."
        )

        raise TokenServiceError(
            "Password-reset token could not be validated."
        ) from exc
