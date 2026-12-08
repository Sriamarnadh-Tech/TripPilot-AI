"""Repair proposal and repair change models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class ProposalStatus(str, enum.Enum):
    """Lifecycle of a repair proposal."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ChangeType(str, enum.Enum):
    """Type of modification inside a repair proposal."""

    REPLACE = "replace"
    RESCHEDULE = "reschedule"
    COST_ADJUST = "cost_adjust"
    REMOVE = "remove"
    KEEP = "keep"


class RepairProposal(TimestampMixin, Base):
    """A minimal-change repair proposal awaiting traveller approval."""

    __tablename__ = "repair_proposals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_report_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("disruption_reports.id", ondelete="SET NULL"), nullable=True
    )
    decision_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    workflow_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default=ProposalStatus.PENDING.value, nullable=False, index=True
    )
    # Optimistic concurrency: the proposal is only valid while the trip is
    # still on this revision number.
    base_revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    changes: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    preserved_activity_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    changed_activity_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_difference: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    objective_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    validation: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    explanation: Mapped[Optional[str]] = mapped_column(nullable=True)
    proposed_snapshot: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    accepted_itinerary_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped["Trip"] = relationship("Trip", back_populates="repair_proposals")  # noqa: F821
    changes_detail: Mapped[list["RepairChange"]] = relationship(
        "RepairChange", back_populates="proposal", cascade="all, delete-orphan"
    )

    @property
    def is_pending(self) -> bool:
        """Return True while the proposal still awaits a traveller decision."""
        return self.status == ProposalStatus.PENDING.value


class RepairChange(TimestampMixin, Base):
    """One explicit modification inside a repair proposal."""

    __tablename__ = "repair_changes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    repair_proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_proposals.id", ondelete="CASCADE"), index=True, nullable=False
    )
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_index: Mapped[int] = mapped_column(Integer, nullable=False)
    change_type: Mapped[str] = mapped_column(String(20), nullable=False)
    old_activity: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    new_activity: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)

    proposal: Mapped["RepairProposal"] = relationship(
        "RepairProposal", back_populates="changes_detail"
    )
