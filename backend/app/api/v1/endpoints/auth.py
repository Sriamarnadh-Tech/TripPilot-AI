
"""
Authentication API endpoints for Trip Pilot AI.

Provides endpoints for registration, login, refresh-token rotation,
logout, authenticated profile retrieval, profile updates, password
changes, password resets, session management, and account deletion.
"""

import logging

from argon2 import PasswordHasher
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.dependencies import (
    get_application_logger,
    get_application_settings,
    get_current_user,
    get_database_session,
    get_password_hasher,
)
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResetPasswordRequest,
    RevokeSessionRequest,
    SessionResponse,
    SessionsResponse,
    TokenResponse,
    UserLoginRequest,
    UserProfileUpdateRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth import (
    AccountNotFoundError,
    AccountServiceError,
    AuthenticationError,
    InactiveAccountError,
    InvalidCredentialsError,
    InvalidCurrentPasswordError,
    InvalidRefreshTokenError,
    InvalidResetTokenError,
    RefreshTokenReuseError,
    RegistrationError,
    TokenServiceError,
    UserAlreadyExistsError,
    authenticate_user,
    change_user_password,
    create_token_pair,
    delete_user_account,
    get_user_profile,
    list_active_refresh_tokens,
    register_user,
    request_password_reset,
    reset_user_password,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    revoke_refresh_token_by_id,
    rotate_refresh_token,
    update_user_profile,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
def register(
    registration_data: UserRegisterRequest,
    db: Session = Depends(get_database_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> User:
    """
    Register a new user account.

    Args:
        registration_data: Validated registration details.
        db: Active database session.
        password_hasher: Configured Argon2id password hasher.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        User: Newly registered user.

    Raises:
        HTTPException: If registration fails or the email is already used.
    """

    try:
        return register_user(
            db=db,
            registration_data=registration_data,
            password_hasher=password_hasher,
            is_active=settings.registration_default_active,
            logger=logger,
        )

    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except (RegistrationError, TokenServiceError) as exc:
        logger.exception("User registration failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration could not be completed.",
        ) from exc


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate a user",
)
def login(
    login_data: UserLoginRequest,
    db: Session = Depends(get_database_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> TokenResponse:
    """
    Authenticate a user and issue an access/refresh token pair.

    Args:
        login_data: Submitted login credentials.
        db: Active database session.
        password_hasher: Configured Argon2id password hasher.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        TokenResponse: Authentication tokens.

    Raises:
        HTTPException: If credentials are invalid or authentication fails.
    """

    try:
        user = authenticate_user(
            db=db,
            login_data=login_data,
            password_hasher=password_hasher,
            logger=logger,
        )

        return create_token_pair(
            db=db,
            user=user,
            settings=settings,
            logger=logger,
        )

    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    except InactiveAccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is currently inactive.",
        ) from exc

    except (AuthenticationError, TokenServiceError) as exc:
        logger.exception("User login failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication could not be completed.",
        ) from exc


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token",
)
def refresh(
    refresh_data: RefreshTokenRequest,
    db: Session = Depends(get_database_session),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> TokenResponse:
    """
    Validate a refresh token and issue a replacement token pair.

    Args:
        refresh_data: Submitted refresh token.
        db: Active database session.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        TokenResponse: Replacement authentication tokens.

    Raises:
        HTTPException: If the refresh token is invalid or reused.
    """

    try:
        return rotate_refresh_token(
            db=db,
            presented_refresh_token=(
                refresh_data.refresh_token.get_secret_value()
            ),
            settings=settings,
            logger=logger,
        )

    except RefreshTokenReuseError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please log in again.",
        ) from exc

    except InvalidRefreshTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    except TokenServiceError as exc:
        logger.exception("Refresh-token rotation failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token refresh could not be completed.",
        ) from exc


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke refresh token",
)
def logout(
    logout_data: LogoutRequest,
    db: Session = Depends(get_database_session),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Revoke the submitted refresh token.

    Args:
        logout_data: Submitted refresh token.
        db: Active database session.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        MessageResponse: Logout confirmation.

    Raises:
        HTTPException: If token revocation fails.
    """

    try:
        revoke_refresh_token(
            db=db,
            presented_refresh_token=(
                logout_data.refresh_token.get_secret_value()
            ),
            settings=settings,
            logger=logger,
        )

        return MessageResponse(
            message="Logout completed successfully."
        )

    except InvalidRefreshTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    except TokenServiceError as exc:
        logger.exception("Logout failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout could not be completed.",
        ) from exc


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get authenticated user profile",
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Return the profile of the currently authenticated user.

    Args:
        current_user: Authenticated user resolved from the access token.

    Returns:
        User: Authenticated user's profile.
    """

    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update authenticated user profile",
)
def update_my_profile(
    update_data: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
    logger: logging.Logger = Depends(get_application_logger),
) -> User:
    """
    Update the profile of the currently authenticated user.

    Args:
        update_data: Requested profile changes.
        current_user: Authenticated user.
        db: Active database session.
        logger: Application logger.

    Returns:
        User: Updated user profile.

    Raises:
        HTTPException: If the update request or database operation fails.
    """

    try:
        return update_user_profile(
            db=db,
            user_id=current_user.id,
            update_data=update_data,
            logger=logger,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except AccountServiceError as exc:
        logger.exception("Profile update failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Profile could not be updated.",
        ) from exc


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change account password",
)
def change_password(
    password_data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Change the password of the authenticated user.

    Args:
        password_data: Current and replacement passwords.
        current_user: Authenticated user.
        db: Active database session.
        password_hasher: Configured Argon2id password hasher.
        logger: Application logger.

    Returns:
        MessageResponse: Password-change confirmation.

    Raises:
        HTTPException: If password verification or update fails.
    """

    try:
        change_user_password(
            db=db,
            user_id=current_user.id,
            current_password=(
                password_data.current_password.get_secret_value()
            ),
            new_password=(
                password_data.new_password.get_secret_value()
            ),
            password_hasher=password_hasher,
            logger=logger,
        )

        return MessageResponse(
            message="Password changed successfully."
        )

    except InvalidCurrentPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The current password is incorrect.",
        ) from exc

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except AccountServiceError as exc:
        logger.exception("Password change failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password could not be changed.",
        ) from exc


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Request a password-reset token",
)
def forgot_password(
    forgot_data: ForgotPasswordRequest,
    db: Session = Depends(get_database_session),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> ForgotPasswordResponse:
    """
    Issue a one-time password-reset token for the submitted email.

    The response is identical whether or not the email is registered,
    so account existence cannot be inferred. Because no email service
    is available yet, the reset token is returned directly in
    non-production environments only.

    Args:
        forgot_data: Submitted email address.
        db: Active database session.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        ForgotPasswordResponse: Uniform status message and, in
            non-production environments, the reset token when the
            account exists.

    Raises:
        HTTPException: If the reset request cannot be processed.
    """

    try:
        reset_token = request_password_reset(
            db=db,
            email=forgot_data.email,
            settings=settings,
            logger=logger,
        )

    except AccountServiceError as exc:
        logger.exception("Password-reset request failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset could not be requested.",
        ) from exc

    if reset_token is None or settings.app_env == "production":
        return ForgotPasswordResponse(
            message=(
                "If the account exists, password-reset instructions "
                "have been issued."
            )
        )

    return ForgotPasswordResponse(
        message=(
            "If the account exists, password-reset instructions "
            "have been issued."
        ),
        reset_token=reset_token,
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Reset the password using a reset token",
)
def reset_password(
    reset_data: ResetPasswordRequest,
    db: Session = Depends(get_database_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    settings: Settings = Depends(get_application_settings),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Replace an account password using a one-time reset token.

    The token is consumed, the new password is stored, and every
    active session of the account is revoked.

    Args:
        reset_data: Submitted reset token and replacement password.
        db: Active database session.
        password_hasher: Configured Argon2id password hasher.
        settings: Application configuration.
        logger: Application logger.

    Returns:
        MessageResponse: Password-reset confirmation.

    Raises:
        HTTPException: If the token is invalid or the reset fails.
    """

    try:
        reset_user_password(
            db=db,
            presented_reset_token=(
                reset_data.reset_token.get_secret_value()
            ),
            new_password=reset_data.new_password.get_secret_value(),
            password_hasher=password_hasher,
            settings=settings,
            logger=logger,
        )

        return MessageResponse(
            message="Password has been reset successfully."
        )

    except InvalidResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except AccountServiceError as exc:
        logger.exception("Password reset failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password could not be reset.",
        ) from exc


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Revoke all active sessions",
)
def logout_all(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Revoke every active refresh-token session of the current user.

    Args:
        current_user: Authenticated user.
        db: Active database session.
        logger: Application logger.

    Returns:
        MessageResponse: Confirmation with the number of sessions
            terminated.

    Raises:
        HTTPException: If session revocation fails.
    """

    try:
        revoked_count = revoke_all_refresh_tokens(
            db=db,
            user_id=current_user.id,
            logger=logger,
        )

    except TokenServiceError as exc:
        logger.exception("Logout-all failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Sessions could not be revoked.",
        ) from exc

    return MessageResponse(
        message=f"{revoked_count} session(s) terminated."
    )


@router.get(
    "/sessions",
    response_model=SessionsResponse,
    summary="List active sessions",
)
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
) -> SessionsResponse:
    """
    List every active refresh-token session of the current user.

    Args:
        current_user: Authenticated user.
        db: Active database session.

    Returns:
        SessionsResponse: Active sessions, newest first.
    """

    active_tokens = list_active_refresh_tokens(
        db=db,
        user_id=current_user.id,
    )

    return SessionsResponse(
        sessions=[
            SessionResponse(
                id=token.id,
                created_at=token.created_at,
                expires_at=token.expires_at,
            )
            for token in active_tokens
        ]
    )


@router.post(
    "/sessions/revoke",
    response_model=MessageResponse,
    summary="Revoke one session",
)
def revoke_session(
    revoke_data: RevokeSessionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Revoke a single refresh-token session by its identifier.

    Only sessions owned by the current user can be revoked.

    Args:
        revoke_data: Identifier of the session to revoke.
        current_user: Authenticated user.
        db: Active database session.
        logger: Application logger.

    Returns:
        MessageResponse: Revocation confirmation.

    Raises:
        HTTPException: If the session does not exist for this user or
            revocation fails.
    """

    try:
        revoked = revoke_refresh_token_by_id(
            db=db,
            user_id=current_user.id,
            refresh_token_record_id=revoke_data.session_id,
            logger=logger,
        )

    except TokenServiceError as exc:
        logger.exception("Session revocation failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Session could not be revoked.",
        ) from exc

    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session was not found.",
        )

    return MessageResponse(message="Session revoked successfully.")


@router.delete(
    "/me",
    response_model=MessageResponse,
    summary="Delete the authenticated account",
)
def delete_my_account(
    confirmation: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_database_session),
    password_hasher: PasswordHasher = Depends(get_password_hasher),
    logger: logging.Logger = Depends(get_application_logger),
) -> MessageResponse:
    """
    Permanently delete the authenticated user account.

    Requires confirmation with the account's current password. All
    related refresh and password-reset tokens are removed.

    Args:
        confirmation: Current password for confirmation.
        current_user: Authenticated user.
        db: Active database session.
        password_hasher: Configured Argon2id password hasher.
        logger: Application logger.

    Returns:
        MessageResponse: Deletion confirmation.

    Raises:
        HTTPException: If confirmation fails or deletion cannot be
            completed.
    """

    try:
        delete_user_account(
            db=db,
            user_id=current_user.id,
            password=confirmation.password.get_secret_value(),
            password_hasher=password_hasher,
            logger=logger,
        )

        return MessageResponse(
            message="Account deleted permanently."
        )

    except InvalidCurrentPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password is incorrect.",
        ) from exc

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except AccountServiceError as exc:
        logger.exception("Account deletion failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account could not be deleted.",
        ) from exc
