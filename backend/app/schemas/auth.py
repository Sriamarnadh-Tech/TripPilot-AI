"""Authentication and account schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.schemas.user import UserOut


class RegisterRequest(BaseModel):
    """User registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    """Credential login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Refresh-token exchange payload."""

    refresh_token: str = Field(min_length=20, max_length=200)


class LogoutRequest(BaseModel):
    """Logout payload for a single session."""

    refresh_token: str = Field(min_length=20, max_length=200)


class ActivationRequest(BaseModel):
    """Account activation payload."""

    token: str = Field(min_length=20, max_length=200)


class ChangePasswordRequest(BaseModel):
    """Password change payload."""

    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    """Profile update payload."""

    full_name: Optional[str] = Field(default=None, max_length=255)


class TokenResponse(BaseModel):
    """Access + refresh token pair issued by login, registration, or refresh."""

    model_config = ConfigDict(from_attributes=True)

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime
    activation_required: bool = False


class RegisterResponse(BaseModel):
    """Registration outcome.

    When activation is required and no email delivery is configured, the
    activation token is returned once, clearly flagged, so the operator can
    hand it to the user through an out-of-band channel in production.
    """

    user: UserOut
    token: Optional[TokenResponse] = None
    activation_required: bool = False
    activation_token: Optional[str] = None
    message: str


class GoogleAuthorizeResponse(BaseModel):
    """Redirect target for the Google OAuth authorization-code flow."""

    authorization_url: str


class GoogleCallbackResponse(BaseModel):
    """Token pair issued after a successful Google OAuth callback."""

    token: TokenResponse
    is_new_user: bool


class ForgotPasswordRequest(BaseModel):
    """Password-reset request payload."""

    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    """Password-reset request outcome (token exposed only in non-production)."""

    message: str
    reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    """Password-reset completion payload."""

    reset_token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    """Account deletion confirmation payload."""

    password: SecretStr = Field(min_length=1, max_length=128)


class SessionResponse(BaseModel):
    """Active refresh-token session metadata."""

    id: str
    created_at: datetime
    expires_at: datetime
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None


class SessionsResponse(BaseModel):
    """List of active sessions for the authenticated user."""

    sessions: list[SessionResponse]


class RevokeSessionRequest(BaseModel):
    """Single-session revocation payload."""

    session_id: str = Field(min_length=1, max_length=64)


class MessageResponse(BaseModel):
    """Simple confirmation message payload."""

    message: str
