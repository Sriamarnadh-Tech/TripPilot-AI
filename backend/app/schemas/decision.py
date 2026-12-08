"""Decision engine schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.common import UuidCoercionMixin


class MLPredictionOut(BaseModel):
    """ML model recommendation details."""

    predicted_action: str
    confidence: float
    class_probabilities: dict
    model_type: str
    model_version: str


class HybridDecisionOut(BaseModel):
    """Result of the safety-gated hybrid decision policy."""

    final_action: str
    selected_action: str
    rule_decision: str
    ml_recommendation: Optional[MLPredictionOut] = None
    ml_available: bool = False
    safety_override: bool = False
    reason_codes: list[str]
    explanation: str
    components: dict
    policy_version: str
    model_version: Optional[str] = None


class DecisionRecordOut(UuidCoercionMixin):
    """Persisted decision record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    disruption_report_id: Optional[str] = None
    final_action: str
    rule_decision: str
    ml_recommendation: Optional[dict] = None
    safety_override: bool
    reason_codes: list[str]
    explanation: Optional[str] = None
    evidence_score: Optional[float] = None
    policy_version: str
    model_version: Optional[str] = None
    decided_at: datetime


class DecisionListResponse(BaseModel):
    """Decision history for a trip."""

    decisions: list[DecisionRecordOut]
