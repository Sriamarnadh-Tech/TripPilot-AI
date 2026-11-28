
"""
Request and response schemas for Trip Pilot AI authentication APIs.

This module defines input validation and response serialization for
registration, login, token management, profile updates, and password changes.
"""

from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
)


Password = Annotated[
    SecretStr,
    Field(min_length=12),
]

FullName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
    ),
]


class UserRegisterRequest(BaseModel):
    """Validate user registration details."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName
    email: EmailStr
    password: Password


class UserLoginRequest(BaseModel):
    """Validate credentials submitted during login."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr


class RefreshTokenRequest(BaseModel):
    """Validate a refresh token submitted for rotation."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr


class LogoutRequest(BaseModel):
    """Validate a refresh token submitted for revocation."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr


class ChangePasswordRequest(BaseModel):
    """Validate the current password and replacement password."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr
    new_password: Password


class ForgotPasswordRequest(BaseModel):
    """Validate the email address submitted for a password reset."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    """Serialize the outcome of a password-reset request.

    reset_token is populated only in non-production environments, where
    no email service exists to deliver the token.
    """

    message: str
    reset_token: str | None = None


class ResetPasswordRequest(BaseModel):
    """Validate a reset token and the replacement password."""

    model_config = ConfigDict(extra="forbid")

    reset_token: SecretStr
    new_password: Password


class DeleteAccountRequest(BaseModel):
    """Validate the password confirmation for account deletion."""

    model_config = ConfigDict(extra="forbid")

    password: SecretStr


class SessionResponse(BaseModel):
    """Serialize an active refresh-token session of the current user."""

    id: int
    created_at: datetime
    expires_at: datetime


class SessionsResponse(BaseModel):
    """Serialize all active sessions of the current user."""

    sessions: list[SessionResponse]


class RevokeSessionRequest(BaseModel):
    """Validate the identifier of a session to revoke."""

    model_config = ConfigDict(extra="forbid")

    session_id: int = Field(gt=0)


class UserProfileUpdateRequest(BaseModel):
    """Validate fields supplied for updating a user profile."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None

    def validate_update_fields(self) -> None:
        """Reject profile update requests containing no changes."""

        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided.")


class UserResponse(BaseModel):
    """Serialize public user information returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    """Serialize access and refresh tokens returned by authentication."""

    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class MessageResponse(BaseModel):
    """Serialize a standard API response message."""

    message: str
