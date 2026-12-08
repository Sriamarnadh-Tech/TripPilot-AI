"""Evidence assessment schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class EvidenceComponents(BaseModel):
    """Individual evidence score components (heuristic values, not probabilities)."""

    reported_confidence: float
    source_reliability: float
    freshness_score: float
    corroboration_score: float
    location_relevance: float
    evidence_score: float
    age_hours: float
    half_life_hours: float
    corroborating_source_count: int
    raw_corroborating_count: int
    conflict_count: int


class EvidenceAssessmentOut(UuidCoercionMixin):
    """Assessment result with full component breakdown and provenance."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[str] = None
    evidence_score: float
    status: str
    decision: str
    reason_codes: list[str]
    reason: Optional[str] = None
    components: dict
    conflicts: Optional[list] = None
    provenance_log: Optional[list] = None
    policy_version: str
    assessed_at: datetime


class AssessmentResponse(BaseModel):
    """Response for on-demand assessment runs."""

    assessment: EvidenceAssessmentOut
    note: str = Field(
        default=(
            "Evidence scores are heuristic decision-support values, "
            "not calibrated probabilities."
        )
    )
