"""Disruption report model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class DisruptionType(str, enum.Enum):
    """Supported disruption categories."""

    WEATHER = "weather"
    CLOSURE = "closure"
    TRANSPORT = "transport"
    REOPENING = "reopening"
    ROAD_ACCESSIBILITY = "road_accessibility"
    SCHEDULE_CHANGE = "schedule_change"
    BUDGET_CHANGE = "budget_change"
    OTHER = "other"


class DisruptionReport(TimestampMixin, Base):
    """A persisted disruption report submitted against a trip."""

    __tablename__ = "disruption_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    affected_day: Mapped[int] = mapped_column(Integer, nullable=False)
    affected_activity_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    source_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    provenance_group: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reported_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    source_reliability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    location_relevance: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    corroborating_sources: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    conflicting_claims: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    location_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    location_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ingested", nullable=False, index=True)
    workflow_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    report_metadata: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)

    trip: Mapped["Trip"] = relationship("Trip", back_populates="disruption_reports")  # noqa: F821
    evidence_sources: Mapped[list["EvidenceSource"]] = relationship(  # noqa: F821
        "EvidenceSource", back_populates="disruption_report", cascade="all, delete-orphan"
    )
    assessments: Mapped[list["EvidenceAssessment"]] = relationship(  # noqa: F821
        "EvidenceAssessment", back_populates="disruption_report", cascade="all, delete-orphan"
    )
    verification_runs: Mapped[list["VerificationRun"]] = relationship(  # noqa: F821
        "VerificationRun", back_populates="disruption_report", cascade="all, delete-orphan"
    )
    decision_records: Mapped[list["DecisionRecord"]] = relationship(  # noqa: F821
        "DecisionRecord", back_populates="disruption_report", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("reported_confidence >= 0 AND reported_confidence <= 1", name="report_confidence_bounded"),
        CheckConstraint("source_reliability >= 0 AND source_reliability <= 1", name="report_reliability_bounded"),
        CheckConstraint("location_relevance >= 0 AND location_relevance <= 1", name="report_location_bounded"),
        CheckConstraint("affected_day >= 1", name="report_day_positive"),
        UniqueConstraint("trip_id", "source_id", name="uq_reports_trip_source_id"),
    )
