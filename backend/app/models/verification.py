"""Verification run and verification source models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class AdapterStatus(str, enum.Enum):
    """Outcome of a single adapter query."""

    SUCCESS = "success"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    ERROR = "error"
    SKIPPED = "skipped"


class VerificationRun(TimestampMixin, Base):
    """One execution of the nine-stage verification workflow."""

    __tablename__ = "verification_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_report_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("disruption_reports.id", ondelete="CASCADE"), index=True, nullable=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    final_decision: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    attempted_providers: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    successful_providers: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    unavailable_providers: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    evidence_references: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    audit_log: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    updated_assessment: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    disruption_report: Mapped[Optional["DisruptionReport"]] = relationship(  # noqa: F821
        "DisruptionReport", back_populates="verification_runs"
    )
    sources: Mapped[list["VerificationSource"]] = relationship(
        "VerificationSource", back_populates="verification_run", cascade="all, delete-orphan"
    )


class VerificationSource(TimestampMixin, Base):
    """Record of one adapter query performed during a verification run."""

    __tablename__ = "verification_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    verification_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("verification_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    adapter_name: Mapped[str] = mapped_column(String(120), nullable=False)
    adapter_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=AdapterStatus.SKIPPED.value, nullable=False)
    query: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    retrieved_evidence: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    verification_run: Mapped["VerificationRun"] = relationship(
        "VerificationRun", back_populates="sources"
    )
