"""User profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.dependencies import CurrentUser, SessionDep
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, UpdateProfileRequest
from app.schemas.user import UserOut
from app.services.auth import account_service

router = APIRouter(prefix="/users", tags=["users"])


def _user_out(user: User) -> UserOut:
    """Map a user ORM object to its API representation."""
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
def get_current_user_profile(user: CurrentUser) -> UserOut:
    """Return the authenticated user's profile."""
    return _user_out(user)


@router.patch("/me", response_model=UserOut)
def update_profile(payload: UpdateProfileRequest, user: CurrentUser, session: SessionDep) -> UserOut:
    """Update the authenticated user's profile."""
    updated = account_service.update_profile(session, user, full_name=payload.full_name)
    return _user_out(updated)


@router.post("/me/change-password")
def change_password(payload: ChangePasswordRequest, user: CurrentUser, session: SessionDep) -> dict[str, object]:
    """Change the account password; every active session is revoked."""
    account_service.change_password(
        session,
        user,
        current_password=payload.current_password.get_secret_value(),
        new_password=payload.new_password.get_secret_value(),
    )
    return {"success": True, "message": "Password changed."}
