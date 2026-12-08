"""Disruption report schemas."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import UuidCoercionMixin


class DisruptionTypeEnum(str, enum.Enum):
    """Disruption categories (preserved from the reference implementation)."""

    weather = "weather"
    closure = "closure"
    transport = "transport"
    reopening = "reopening"
    road_accessibility = "road_accessibility"
    schedule_change = "schedule_change"
    budget_change = "budget_change"
    other = "other"


class EvidenceInput(BaseModel):
    """An evidence report about an observed or potential disruption.

    Field semantics mirror the reference implementation so existing clients
    and research scenarios remain compatible.
    """

    disruption_type: DisruptionTypeEnum = DisruptionTypeEnum.weather
    affected_day: int = Field(ge=1, le=365)
    affected_activity_index: int = Field(default=0, ge=0, le=50)
    source: str = Field(min_length=1, max_length=200)
    source_id: Optional[str] = Field(default=None, max_length=200)
    provenance_group: Optional[str] = Field(default=None, max_length=200)
    observed_at: str
    valid_until: Optional[str] = None
    confidence: float = Field(ge=0, le=1)
    source_reliability: float = Field(default=0.5, ge=0, le=1)
    location_relevance: float = Field(default=1.0, ge=0, le=1)
    claim: str = Field(min_length=1, max_length=1000)
    corroborating_sources: list[str] = Field(default_factory=list, max_length=50)
    conflicting_claims: list[str] = Field(default_factory=list, max_length=50)
    location_latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    location_longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("observed_at", "valid_until")
    @classmethod
    def _validate_iso_timestamp(cls, value: Optional[str]) -> Optional[str]:
        """Ensure timestamp fields are ISO-8601 parseable."""
        if value is None:
            return None
        from app.services.evidence.assessment_engine import parse_timestamp

        parse_timestamp(value, "timestamp")
        return value


class DisruptionSubmitRequest(BaseModel):
    """Submit a disruption report for a trip."""

    report: EvidenceInput


class DisruptionReportOut(UuidCoercionMixin):
    """Persisted disruption report representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    disruption_type: str
    affected_day: int
    affected_activity_index: int
    source: str
    source_id: Optional[str] = None
    provenance_group: Optional[str] = None
    observed_at: datetime
    valid_until: Optional[datetime] = None
    reported_confidence: float
    source_reliability: float
    location_relevance: float
    claim: str
    corroborating_sources: list[str]
    conflicting_claims: list[str]
    status: str
    created_at: datetime


class DisruptionProcessResponse(BaseModel):
    """Outcome of processing a disruption through the orchestration workflow."""

    success: bool
    status: str
    decision: str
    action: Optional[str] = None
    decision_result: Optional[dict] = None
    proposed_revision: Optional[int] = None
    current_revision: Optional[int] = None
    repair_proposal_id: Optional[str] = None
    changes: list = Field(default_factory=list)
    trace: list = Field(default_factory=list)
    explanation: Optional[str] = None
    workflow_id: Optional[str] = None
    llm_used: bool = False
