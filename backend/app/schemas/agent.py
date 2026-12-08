"""Agent workflow schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class TripUnderstandingRequest(BaseModel):
    """Natural-language trip request for the Trip Understanding Agent."""

    request_text: str = Field(min_length=5, max_length=4000)
    # Optional caller-known fields; the agent must never invent these.
    known_destination: Optional[str] = Field(default=None, max_length=150)
    known_start_date: Optional[str] = None
    known_end_date: Optional[str] = None
    known_budget: Optional[float] = Field(default=None, gt=0)
    known_currency: Optional[str] = Field(default=None, min_length=3, max_length=3)


class TripUnderstandingOut(BaseModel):
    """Structured trip specification extracted by the Trip Understanding Agent."""

    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    budget: Optional[float] = None
    currency: Optional[str] = None
    travelers: Optional[int] = None
    interests: list[str] = Field(default_factory=list)
    travel_style: Optional[str] = None
    accessibility_requirements: Optional[str] = None
    constraints: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0, le=1)
    notes: list[str] = Field(default_factory=list)


class PlanningWorkflowRequest(BaseModel):
    """Request a full agent-driven initial planning workflow."""

    request_text: str = Field(min_length=5, max_length=4000)
    structured: Optional[TripUnderstandingOut] = None
    use_llm: bool = True


class AgentExecutionOut(UuidCoercionMixin):
    """Traced single agent-node execution."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_name: str
    node_name: str
    attempt: int
    status: str
    output: Optional[dict] = None
    tool_calls: Optional[list] = None
    error: Optional[str] = None
    llm_model: Optional[str] = None
    latency_ms: Optional[float] = None
    started_at: datetime
    finished_at: Optional[datetime] = None


class AgentWorkflowOut(UuidCoercionMixin):
    """Persisted workflow run with status and result."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: Optional[str] = None
    workflow_type: str
    status: str
    thread_id: str
    current_node: Optional[str] = None
    result: Optional[dict] = None
    error: Optional[str] = None
    llm_used: bool
    started_at: datetime
    finished_at: Optional[datetime] = None


class WorkflowStartResponse(BaseModel):
    """Response when a workflow has been started."""

    workflow: AgentWorkflowOut
    message: str


class LLMStatusResponse(BaseModel):
    """LLM availability report."""

    configured: bool
    available: bool
    model: Optional[str] = None
    base_url: str
    detail: Optional[str] = None
