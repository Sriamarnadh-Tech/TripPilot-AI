"""Authentication endpoints: register, login, refresh, logout, OAuth, activation."""

from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Request, Response, status

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, SessionDep
from app.core.exceptions import AuthorizationError, ValidationError
from app.schemas.auth import (
    ActivationRequest,
    ChangePasswordRequest,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    GoogleAuthorizeResponse,
    GoogleCallbackResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    RevokeSessionRequest,
    SessionResponse,
    SessionsResponse,
    TokenResponse,
    UpdateProfileRequest,
)
from app.schemas.user import UserOut
from app.services.auth import account_service, token_service
from app.services.auth.google_oauth import build_authorization_url, exchange_code_for_id_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _client_meta(request: Request) -> dict[str, str | None]:
    """Extract user-agent and client IP from the request."""
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip_address": request.client.host if request.client else None,
    }


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, session: SessionDep, request: Request) -> RegisterResponse:
    """Create a new account and issue a token pair."""
    cfg = get_settings()
    user, activation_token = account_service.register_user(
        session,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )

    response = RegisterResponse(
        user=UserOut(
            id=str(user.id),
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            activation_status=user.activation_status,
            is_google_account=user.is_google_account,
            created_at=user.created_at,
        ),
        activation_required=activation_token is not None,
        activation_token=activation_token if cfg.environment != "production" else None,
        message=(
            "Account created. Activation required before sign-in; the activation "
            "token must be delivered through a secure out-of-band channel."
            if activation_token is not None
            else "Account created and signed in."
        ),
    )

    if activation_token is None:
        access, refresh, expires_at = token_service.issue_token_pair(
            session, user, **_client_meta(request)
        )
        response.token = TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_at=expires_at,
        )
    return response


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: SessionDep, request: Request) -> TokenResponse:
    """Authenticate with e-mail and password."""
    user = account_service.authenticate_user(session, email=payload.email, password=payload.password)
    access, refresh, expires_at = token_service.issue_token_pair(session, user, **_client_meta(request))
    return TokenResponse(access_token=access, refresh_token=refresh, expires_at=expires_at)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, session: SessionDep, request: Request) -> TokenResponse:
    """Rotate a refresh token into a fresh token pair.

    Reuse of an already-rotated token revokes the whole rotation family.
    """
    meta = _client_meta(request)
    user, access, new_refresh, expires_at = token_service.rotate_refresh_token(
        session, payload.refresh_token, **meta
    )
    return TokenResponse(access_token=access, refresh_token=new_refresh, expires_at=expires_at)


@router.post("/logout")
def logout(payload: LogoutRequest, session: SessionDep) -> dict[str, object]:
    """Revoke the presented refresh token."""
    revoked = token_service.revoke_refresh_token(session, payload.refresh_token)
    return {"success": True, "revoked": revoked}


@router.post("/logout-all")
def logout_all(session: SessionDep, user: CurrentUser) -> dict[str, object]:
    """Revoke every active session of the authenticated user."""
    count = token_service.revoke_all_sessions(session, user.id)
    return {"success": True, "revoked_sessions": count}


@router.post("/activate", response_model=UserOut)
def activate(payload: ActivationRequest, session: SessionDep) -> UserOut:
    """Activate a pending account with its activation token."""
    user = account_service.activate_account(session, token=payload.token)
    return UserOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        activation_status=user.activation_status,
        is_google_account=user.is_google_account,
        created_at=user.created_at,
    )


@router.get("/google/authorize", response_model=GoogleAuthorizeResponse)
def google_authorize() -> GoogleAuthorizeResponse:
    """Return the Google OAuth consent redirect URL (requires configuration)."""
    state = secrets.token_urlsafe(24)
    url = build_authorization_url(state)
    return GoogleAuthorizeResponse(authorization_url=url)


@router.get("/google/callback", response_model=GoogleCallbackResponse)
def google_callback(code: str, session: SessionDep, request: Request) -> GoogleCallbackResponse:
    """Handle the Google OAuth redirect and issue a token pair."""
    claims = exchange_code_for_id_token(code)
    email = claims.get("email")
    subject = claims.get("sub")
    if not email or not subject:
        raise AuthorizationError("Google account did not provide required claims.")
    user, created = account_service.upsert_google_user(
        session, subject=str(subject), email=str(email), full_name=claims.get("name")
    )
    meta = _client_meta(request)
    access, refresh, expires_at = token_service.issue_token_pair(session, user, **meta)
    return GoogleCallbackResponse(
        token=TokenResponse(access_token=access, refresh_token=refresh, expires_at=expires_at),
        is_new_user=created,
    )


def _user_out(user) -> UserOut:
    """Map a User ORM object to UserOut."""
    return UserOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        activation_status=user.activation_status,
        is_google_account=user.is_google_account,
        created_at=user.created_at,
    )


@router.get("/me", response_model=UserOut)
def get_me(user: CurrentUser) -> UserOut:
    """Return the authenticated user's profile."""
    return _user_out(user)


@router.patch("/me", response_model=UserOut)
def patch_me(payload: UpdateProfileRequest, user: CurrentUser, session: SessionDep) -> UserOut:
    """Update the authenticated user's profile."""
    updated = account_service.update_profile(session, user, full_name=payload.full_name)
    return _user_out(updated)


@router.delete("/me", response_model=MessageResponse)
def delete_me(payload: DeleteAccountRequest, user: CurrentUser, session: SessionDep) -> MessageResponse:
    """Permanently delete the authenticated user's account."""
    account_service.delete_account(
        session, user, password=payload.password.get_secret_value()
    )
    return MessageResponse(message="Account deleted permanently.")


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest, user: CurrentUser, session: SessionDep
) -> MessageResponse:
    """Change the account password and revoke all active refresh-token sessions."""
    account_service.change_password(
        session,
        user,
        current_password=payload.current_password.get_secret_value(),
        new_password=payload.new_password.get_secret_value(),
    )
    return MessageResponse(message="Password changed successfully.")


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(payload: ForgotPasswordRequest, session: SessionDep) -> ForgotPasswordResponse:
    """Issue a one-time password-reset token (returned only in non-production)."""
    cfg = get_settings()
    token = account_service.request_password_reset(session, email=payload.email)
    return ForgotPasswordResponse(
        message="If the account exists, password-reset instructions have been issued.",
        reset_token=token if cfg.environment != "production" else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, session: SessionDep) -> MessageResponse:
    """Consume a one-time password-reset token and set a new password."""
    account_service.reset_password(
        session, reset_token=payload.reset_token, new_password=payload.new_password
    )
    return MessageResponse(message="Password reset successfully.")


@router.get("/sessions", response_model=SessionsResponse)
def list_sessions(user: CurrentUser, session: SessionDep) -> SessionsResponse:
    """List active refresh-token sessions for the authenticated user."""
    rows = token_service.list_active_sessions(session, user.id)
    return SessionsResponse(
        sessions=[
            SessionResponse(
                id=str(row.id),
                created_at=row.created_at,
                expires_at=row.expires_at,
                user_agent=row.user_agent,
                ip_address=row.ip_address,
            )
            for row in rows
        ]
    )


@router.post("/sessions/revoke", response_model=MessageResponse)
def revoke_session(
    payload: RevokeSessionRequest, user: CurrentUser, session: SessionDep
) -> MessageResponse:
    """Revoke one active refresh-token session owned by the authenticated user."""
    token_service.revoke_session_by_id(
        session, session_id=payload.session_id, user_id=user.id
    )
    return MessageResponse(message="Session revoked successfully.")
