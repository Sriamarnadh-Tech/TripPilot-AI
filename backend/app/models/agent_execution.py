"""Agent workflow and agent execution persistence models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class WorkflowType(str, enum.Enum):
    """Supported workflow kinds."""

    INITIAL_PLANNING = "initial_planning"
    DISRUPTION_PROCESSING = "disruption_processing"
    REPAIR = "repair"


class WorkflowStatus(str, enum.Enum):
    """Workflow lifecycle."""

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionStatus(str, enum.Enum):
    """Single agent-node execution outcome."""

    SUCCESS = "success"
    FAILED = "failed"
    MODEL_UNAVAILABLE = "model_unavailable"
    VALIDATION_ERROR = "validation_error"
    SKIPPED = "skipped"


class AgentWorkflow(TimestampMixin, Base):
    """A persisted LangGraph workflow run."""

    __tablename__ = "agent_workflows"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True, nullable=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(30), default=WorkflowStatus.PENDING.value, nullable=False, index=True
    )
    thread_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    current_node: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    state_snapshot: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    result: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    llm_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped[Optional["Trip"]] = relationship("Trip", back_populates="workflows")  # noqa: F821
    executions: Mapped[list["AgentExecution"]] = relationship(
        "AgentExecution", back_populates="workflow", cascade="all, delete-orphan"
    )


class AgentExecution(TimestampMixin, Base):
    """Traced execution of one agent node inside a workflow."""

    __tablename__ = "agent_executions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_workflows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    agent_name: Mapped[str] = mapped_column(String(60), nullable=False)
    node_name: Mapped[str] = mapped_column(String(80), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    input: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    output: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    tool_calls: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    llm_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    workflow: Mapped["AgentWorkflow"] = relationship(
        "AgentWorkflow", back_populates="executions"
    )
