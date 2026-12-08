"""User account model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utcnow


class ActivationStatus(str, enum.Enum):
    """Account activation lifecycle."""

    PENDING = "pending"
    ACTIVE = "active"


class User(TimestampMixin, Base):
    """A registered traveller account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    activation_status: Mapped[str] = mapped_column(
        String(20), default=ActivationStatus.ACTIVE.value, nullable=False
    )
    activation_token_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    activation_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    google_subject: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(  # noqa: F821
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )
    password_reset_tokens: Mapped[list["PasswordResetToken"]] = relationship(  # noqa: F821
        "PasswordResetToken", back_populates="user", cascade="all, delete-orphan"
    )
    trips: Mapped[list["Trip"]] = relationship(  # noqa: F821
        "Trip", back_populates="user", cascade="all, delete-orphan"
    )
    feedback: Mapped[list["UserFeedback"]] = relationship(  # noqa: F821
        "UserFeedback", back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def is_google_account(self) -> bool:
        """Return True when the account is linked to Google OAuth."""
        return self.google_subject is not None

    def needs_reactivation(self, required: bool) -> bool:
        """Return True when activation policy requires an inactive account."""
        return required and self.activation_status != ActivationStatus.ACTIVE.value

    @staticmethod
    def default_activation_expiry(days: int) -> datetime:
        """Return the default activation-token expiry for a given lifetime."""
        return utcnow() + timedelta(days=days)
