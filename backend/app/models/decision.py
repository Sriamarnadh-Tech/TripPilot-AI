"""Hybrid decision record model."""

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


class DecisionAction(str, enum.Enum):
    """Canonical decision actions."""

    RETAIN = "retain"
    VERIFY = "verify"
    WARN = "warn"
    REPAIR = "repair"


class DecisionRecord(TimestampMixin, Base):
    """Audit record of one hybrid decision-engine execution."""

    __tablename__ = "decision_records"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=False
    )
    disruption_report_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("disruption_reports.id", ondelete="CASCADE"), index=True, nullable=True
    )
    final_action: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    rule_decision: Mapped[str] = mapped_column(String(20), nullable=False)
    ml_recommendation: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    ml_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    safety_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason_codes: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    components: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    evidence_references: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    policy_version: Mapped[str] = mapped_column(String(20), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    disruption_report: Mapped[Optional["DisruptionReport"]] = relationship(  # noqa: F821
        "DisruptionReport", back_populates="decision_records"
    )
    feedback: Mapped[list["UserFeedback"]] = relationship(  # noqa: F821
        "UserFeedback", back_populates="decision_record"
    )
