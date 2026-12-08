"""User feedback model."""

from __future__ import annotations

import enum
import uuid
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class FeedbackCategory(str, enum.Enum):
    """Feedback categories supported by the API."""

    DECISION_QUALITY = "decision_quality"
    ITINERARY_QUALITY = "itinerary_quality"
    PLACE_QUALITY = "place_quality"
    REPAIR_QUALITY = "repair_quality"
    GENERAL = "general"
    CORRECTION = "correction"


class UserFeedback(TimestampMixin, Base):
    """Traveller feedback attached to a trip and optionally to a decision."""

    __tablename__ = "user_feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    decision_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("decision_records.id", ondelete="SET NULL"), nullable=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(30), default=FeedbackCategory.DECISION_QUALITY.value, nullable=False
    )
    correction: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="feedback")  # noqa: F821
    trip: Mapped["Trip"] = relationship("Trip", back_populates="feedback")  # noqa: F821
    decision_record: Mapped[Optional["DecisionRecord"]] = relationship(  # noqa: F821
        "DecisionRecord", back_populates="feedback"
    )

    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="feedback_rating_range"),
    )
