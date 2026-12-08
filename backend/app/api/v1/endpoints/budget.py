"""Budget endpoints: modify budget with validated, revisioned adjustments."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, SessionDep
from app.services.budget.service import repair_itinerary_budget
from app.services.revision.revision_service import (
    get_current_itinerary,
    get_itinerary_as_proposal,
    get_revision_history,
)
from app.services.trip.trip_service import get_owned_trip
from app.services.validation.engine import validate_itinerary

router = APIRouter(prefix="/trips", tags=["budget"])


class BudgetUpdateRequest(BaseModel):
    """Budget modification payload; currency never changes silently."""

    new_budget: float = Field(gt=0)


@router.post("/{trip_id}/budget")
def update_budget(
    trip_id: str,
    payload: BudgetUpdateRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Modify the trip budget and adjust activity cost estimates to fit.

    Creates a validated new revision (``budget_adjustment``). The adjustment
    respects the configured minimum activity cost; if the budget cannot be
    satisfied, the request fails with 422 — no silent currency conversion or
    invented rates.
    """
    from decimal import Decimal

    from app.models.itinerary import ItinerarySource
    from app.models.itinerary_revision import RevisionAction
    from app.services.revision.revision_service import commit_new_revision

    trip = get_owned_trip(session, trip_id, user)
    new_budget = Decimal(str(payload.new_budget))

    itinerary_row = get_current_itinerary(session, trip)
    if itinerary_row is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Trip has no committed itinerary; plan a trip first.")

    proposal = get_itinerary_as_proposal(itinerary_row)
    proposal, changes = repair_itinerary_budget(proposal, new_budget)

    validation = validate_itinerary(
        proposal.days,
        new_budget,
        proposal.currency,
        travelers=trip.travelers,
        accessibility_required=bool(trip.preferences and trip.preferences.accessibility_required),
        trip_start=trip.start_date,
        trip_end=trip.end_date,
    )
    if not validation.is_valid:
        from app.core.exceptions import ValidationError

        raise ValidationError(
            "Revised itinerary failed budget validation.",
            details={"errors": [e.model_dump() for e in validation.errors]},
        )

    trip.budget = new_budget
    itinerary, revision_entry = commit_new_revision(
        session,
        trip,
        proposal,
        action=RevisionAction.BUDGET_ADJUSTMENT,
        reason=f"Budget adjusted to {new_budget} {trip.currency}.",
        source=ItinerarySource.BUDGET_ADJUSTMENT,
        changes={"cost_adjustments": changes},
        validation=validation.model_dump(mode="json"),
    )

    return {
        "success": True,
        "trip_id": str(trip.id),
        "revision": revision_entry.revision_number,
        "budget": str(new_budget),
        "currency": trip.currency,
        "changes": changes,
        "validation": validation.model_dump(mode="json"),
    }


@router.get("/{trip_id}/budget/history")
def budget_history(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Budget-related revision history for a trip."""
    trip = get_owned_trip(session, trip_id, user)
    revisions = [r for r in get_revision_history(session, trip) if r["action"] == "budget_adjustment"]
    return {"budget_history": revisions, "current_budget": str(trip.budget), "currency": trip.currency}
