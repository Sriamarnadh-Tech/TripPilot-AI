"""Itinerary snapshot and activity models."""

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
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class ItinerarySource(str, enum.Enum):
    """How an itinerary snapshot was produced."""

    AGENT_INITIAL = "agent_initial"
    DETERMINISTIC_INITIAL = "deterministic_initial"
    AGENT_REPAIR = "agent_repair"
    DETERMINISTIC_REPAIR = "deterministic_repair"
    BUDGET_ADJUSTMENT = "budget_adjustment"
    MANUAL = "manual"


class Itinerary(TimestampMixin, Base):
    """A full itinerary snapshot tied to a trip revision."""

    __tablename__ = "itineraries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    role: Mapped[str] = mapped_column(String(20), default="accepted", nullable=False, index=True)
    source: Mapped[str] = mapped_column(
        String(30), default=ItinerarySource.DETERMINISTIC_INITIAL.value, nullable=False
    )
    validation: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    is_original: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    trip: Mapped["Trip"] = relationship("Trip", back_populates="itineraries")  # noqa: F821
    activities: Mapped[list["ItineraryActivity"]] = relationship(
        "ItineraryActivity",
        back_populates="itinerary",
        cascade="all, delete-orphan",
        order_by="ItineraryActivity.day_number, ItineraryActivity.activity_index",
    )
    revision_entry: Mapped[Optional["ItineraryRevision"]] = relationship(  # noqa: F821
        "ItineraryRevision", back_populates="itinerary", uselist=False
    )

    __table_args__ = (
        UniqueConstraint("trip_id", "revision_number", name="uq_itineraries_trip_revision"),
        CheckConstraint("revision_number >= 0", name="itineraries_revision_nonnegative"),
    )


class ItineraryActivity(TimestampMixin, Base):
    """A single scheduled activity inside an itinerary snapshot."""

    __tablename__ = "itinerary_activities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    itinerary_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("itineraries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_index: Mapped[int] = mapped_column(Integer, nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(nullable=True)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    cost_is_estimate: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    place_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("places.id", ondelete="SET NULL"), nullable=True
    )
    is_real_place: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    interest_match: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    data_source: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    provenance: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    opening_hours: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(nullable=True)

    itinerary: Mapped["Itinerary"] = relationship("Itinerary", back_populates="activities")
    place: Mapped[Optional["Place"]] = relationship("Place", back_populates="activities")  # noqa: F821

    __table_args__ = (
        UniqueConstraint(
            "itinerary_id", "day_number", "activity_index",
            name="uq_activities_slot",
        ),
        CheckConstraint("duration_minutes > 0", name="activities_duration_positive"),
        CheckConstraint("day_number >= 1", name="activities_day_positive"),
        CheckConstraint("estimated_cost >= 0", name="activities_cost_nonnegative"),
    )
