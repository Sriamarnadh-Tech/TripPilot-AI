"""Itinerary revision ledger model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class RevisionAction(str, enum.Enum):
    """Why a revision was committed."""

    INITIAL_PLAN = "initial_plan"
    REPAIR_ACCEPTED = "repair_accepted"
    BUDGET_ADJUSTMENT = "budget_adjustment"
    MANUAL_UPDATE = "manual_update"


class ItineraryRevision(TimestampMixin, Base):
    """Ledger entry for one committed revision of a trip's itinerary."""

    __tablename__ = "itinerary_revisions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    itinerary_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("itineraries.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    decision_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    changes: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    committed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    trip: Mapped["Trip"] = relationship("Trip", back_populates="revisions")  # noqa: F821
    itinerary: Mapped["Itinerary"] = relationship("Itinerary", back_populates="revision_entry")

    __table_args__ = (
        UniqueConstraint("trip_id", "revision_number", name="uq_revisions_trip_revision"),
    )
