"""Repair proposal and approval schemas."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class RepairChangeOut(BaseModel):
    """One explicit modification inside a repair proposal."""

    day_number: int
    activity_index: int
    change_type: str
    old_activity: Optional[dict] = None
    new_activity: Optional[dict] = None
    reason: str


class RepairProposalOut(UuidCoercionMixin):
    """Repair preview awaiting traveller approval."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    status: str
    base_revision_number: int
    proposed_revision_number: int
    changes: list
    preserved_activity_count: int
    changed_activity_count: int
    estimated_cost_difference: Decimal
    objective_score: Optional[float] = None
    validation: Optional[dict] = None
    explanation: Optional[str] = None
    proposed_snapshot: Optional[dict] = None
    created_at: Optional[str] = None


class AcceptProposalRequest(BaseModel):
    """Accept a repair proposal and commit the revision transactionally."""

    # Optimistic concurrency: the caller must confirm the revision the
    # proposal was built on still matches the trip's current revision.
    expected_base_revision: int = Field(ge=0)


class RejectProposalRequest(BaseModel):
    """Reject a repair proposal; the accepted itinerary stays intact."""

    reason: str = Field(default="Traveller preferred retaining the current itinerary.", max_length=500)


class ProposalListResponse(BaseModel):
    """Repair proposals for a trip."""

    proposals: list[RepairProposalOut]
