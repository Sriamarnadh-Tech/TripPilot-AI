"""Refresh token model with rotation families and reuse detection."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class RefreshToken(TimestampMixin, Base):
    """An issued refresh token.

    Only the SHA-256 hash of the token is persisted. ``family_id`` links the
    tokens produced by one login chain: rotation issues a new row in the same
    family, and presenting a rotated (already-used) token revokes the family.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_token_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")  # noqa: F821

    __table_args__ = (UniqueConstraint("family_id", "token_hash", name="uq_family_token"),)

    @property
    def is_expired(self) -> bool:
        """Return True when the token lifetime has ended."""
        return self.expires_at is not None and self.expires_at <= datetime.now(self.expires_at.tzinfo or None)

    @property
    def is_revoked(self) -> bool:
        """Return True when the token has been revoked."""
        return self.revoked_at is not None

    @property
    def is_used(self) -> bool:
        """Return True when the token was already rotated (reuse indicator)."""
        return self.used_at is not None

    @property
    def is_active(self) -> bool:
        """Return True when the token may currently be exchanged."""
        return not self.is_revoked and not self.is_used and not self.is_expired
