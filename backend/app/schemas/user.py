"""User profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr

from app.schemas.common import UuidCoercionMixin


class UserOut(UuidCoercionMixin):
    """Public user representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: Optional[str] = None
    is_active: bool
    activation_status: str
    is_google_account: bool
    created_at: datetime
