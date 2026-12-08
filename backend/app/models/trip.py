"""Trip and trip preference models."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401  (kept for PG-specific tuning)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class TripStatus(str, enum.Enum):
    """Trip lifecycle status."""

    PLANNING = "planning"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class TravelStyle(str, enum.Enum):
    """Supported travel styles."""

    BUDGET_FRIENDLY = "budget_friendly"
    BALANCED = "balanced"
    COMFORT = "comfort"


class Interest(str, enum.Enum):
    """Supported traveller interests."""

    NATURE = "nature"
    ADVENTURE = "adventure"
    HISTORY = "history"
    FOOD = "food"
    SHOPPING = "shopping"
    RELAXATION = "relaxation"


class Trip(TimestampMixin, Base):
    """A trip owned by exactly one user."""

    __tablename__ = "trips"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    destination: Mapped[str] = mapped_column(String(150), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    travelers: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(20), default=TripStatus.PLANNING.value, nullable=False, index=True
    )
    current_revision_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    destination_latitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    destination_longitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    destination_resolved: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    natural_language_request: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    preferences: Mapped[Optional["TripPreference"]] = relationship(
        "TripPreference", back_populates="trip", uselist=False, cascade="all, delete-orphan"
    )
    user: Mapped["User"] = relationship("User", back_populates="trips")  # noqa: F821
    itineraries: Mapped[list["Itinerary"]] = relationship(  # noqa: F821
        "Itinerary", back_populates="trip", cascade="all, delete-orphan"
    )
    revisions: Mapped[list["ItineraryRevision"]] = relationship(  # noqa: F821
        "ItineraryRevision", back_populates="trip", cascade="all, delete-orphan"
    )
    disruption_reports: Mapped[list["DisruptionReport"]] = relationship(  # noqa: F821
        "DisruptionReport", back_populates="trip", cascade="all, delete-orphan"
    )
    repair_proposals: Mapped[list["RepairProposal"]] = relationship(  # noqa: F821
        "RepairProposal", back_populates="trip", cascade="all, delete-orphan"
    )
    feedback: Mapped[list["UserFeedback"]] = relationship(  # noqa: F821
        "UserFeedback", back_populates="trip", cascade="all, delete-orphan"
    )
    workflows: Mapped[list["AgentWorkflow"]] = relationship(  # noqa: F821
        "AgentWorkflow", back_populates="trip", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="trip_dates_ordered"),
        CheckConstraint("budget >= 0", name="trip_budget_nonnegative"),
        CheckConstraint("travelers >= 1", name="trip_travelers_positive"),
    )

    @property
    def trip_days(self) -> int:
        """Return the number of trip days inclusive of both endpoints."""
        return (self.end_date - self.start_date).days + 1


class TripPreference(TimestampMixin, Base):
    """Structured traveller preferences attached 1:1 to a trip."""

    __tablename__ = "trip_preferences"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    interests: Mapped[list[str]] = mapped_column(JSONVariant, default=list, nullable=False)
    travel_style: Mapped[str] = mapped_column(
        String(30), default=TravelStyle.BALANCED.value, nullable=False
    )
    daily_start_time: Mapped[str] = mapped_column(String(5), default="09:00", nullable=False)
    daily_end_time: Mapped[str] = mapped_column(String(5), default="20:00", nullable=False)
    accessibility_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accessibility_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    additional_preferences: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)

    trip: Mapped["Trip"] = relationship("Trip", back_populates="preferences")
