"""One-time password-reset token model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class PasswordResetToken(TimestampMixin, Base):
    """Persisted one-time password-reset token (only SHA-256 hash stored)."""

    __tablename__ = "password_reset_tokens"

    __table_args__ = (
        Index("ix_password_reset_tokens_user_id_used_at", "user_id", "used_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(  # noqa: F821
        "User", back_populates="password_reset_tokens"
    )

    @property
    def is_used(self) -> bool:
        """Return True when the reset token has already been consumed."""
        return self.used_at is not None

    @property
    def is_expired(self) -> bool:
        """Return True when the reset token lifetime has ended."""
        if self.expires_at is None:
            return False
        now = datetime.now(timezone.utc)
        expires = (
            self.expires_at
            if self.expires_at.tzinfo is not None
            else self.expires_at.replace(tzinfo=timezone.utc)
        )
        return expires <= now
