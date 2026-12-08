"""Evidence source and evidence assessment models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class EvidenceProvenance(str, enum.Enum):
    """How an evidence record entered the system."""

    SUBMITTED = "submitted"          # user-submitted report
    RETRIEVED = "retrieved"          # fetched by a verification adapter
    SIMULATED = "simulated"          # deterministic/simulated adapter output
    AGENT_DERIVED = "agent_derived"  # summarized by an agent from other records


class EvidenceSource(TimestampMixin, Base):
    """A single normalized evidence record (claim from one source)."""

    __tablename__ = "evidence_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_report_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("disruption_reports.id", ondelete="CASCADE"), index=True, nullable=True
    )
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    provenance_group: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    provenance_root: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    provenance: Mapped[str] = mapped_column(
        String(20), default=EvidenceProvenance.SUBMITTED.value, nullable=False
    )
    is_independent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    polarity: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)

    disruption_report: Mapped[Optional["DisruptionReport"]] = relationship(  # noqa: F821
        "DisruptionReport", back_populates="evidence_sources"
    )


class EvidenceAssessment(TimestampMixin, Base):
    """The output of one evidence-assessment run."""

    __tablename__ = "evidence_assessments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_report_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("disruption_reports.id", ondelete="CASCADE"), index=True, nullable=True
    )
    verification_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    evidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    reason_codes: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    components: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    conflicts: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    provenance_log: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    policy_version: Mapped[str] = mapped_column(String(20), nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    disruption_report: Mapped[Optional["DisruptionReport"]] = relationship(  # noqa: F821
        "DisruptionReport", back_populates="assessments"
    )
