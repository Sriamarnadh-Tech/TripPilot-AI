
"""
Authentication service package for Trip Pilot AI.

Provides a centralized interface for registration, authentication,
token management, and account management services.
"""

from app.services.auth.account_service import (
    AccountNotFoundError,
    AccountServiceError,
    InvalidCurrentPasswordError,
    change_user_password,
    delete_user_account,
    get_user_profile,
    request_password_reset,
    reset_user_password,
    update_user_profile,
)

from app.services.auth.authentication import (
    AuthenticationError,
    InactiveAccountError,
    InvalidCredentialsError,
    authenticate_user,
)

from app.services.auth.registration import (
    RegistrationError,
    UserAlreadyExistsError,
    register_user,
)

from app.services.auth.token_service import (
    InvalidRefreshTokenError,
    InvalidResetTokenError,
    RefreshTokenReuseError,
    TokenServiceError,
    create_token_pair,
    issue_password_reset_token,
    list_active_refresh_tokens,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    revoke_refresh_token_by_id,
    rotate_refresh_token,
)


__all__ = [
    "AccountNotFoundError",
    "AccountServiceError",
    "AuthenticationError",
    "InactiveAccountError",
    "InvalidCredentialsError",
    "InvalidCurrentPasswordError",
    "InvalidRefreshTokenError",
    "InvalidResetTokenError",
    "RefreshTokenReuseError",
    "RegistrationError",
    "TokenServiceError",
    "UserAlreadyExistsError",
    "authenticate_user",
    "change_user_password",
    "create_token_pair",
    "delete_user_account",
    "get_user_profile",
    "issue_password_reset_token",
    "list_active_refresh_tokens",
    "register_user",
    "request_password_reset",
    "reset_user_password",
    "revoke_all_refresh_tokens",
    "revoke_refresh_token",
    "revoke_refresh_token_by_id",
    "rotate_refresh_token",
    "update_user_profile",
]
