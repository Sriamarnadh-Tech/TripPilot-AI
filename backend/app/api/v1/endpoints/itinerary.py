"""Itinerary endpoints: current, original, and per-revision snapshots."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.dependencies import CurrentUser, SessionDep
from app.core.exceptions import ValidationError
from app.models.itinerary import ItinerarySource
from app.models.itinerary_revision import RevisionAction
from app.schemas.itinerary import DayPlanProposal, ItineraryProposal
from app.services.revision.revision_service import (
    commit_new_revision,
    get_current_itinerary,
    get_itinerary_as_proposal,
    get_original_itinerary,
    itinerary_to_dict,
)
from app.services.trip.trip_service import get_owned_trip
from app.services.validation.engine import validate_itinerary

router = APIRouter(prefix="/trips", tags=["itinerary"])


@router.get("/{trip_id}/itinerary/current")
def get_current(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Return the accepted (current) itinerary snapshot."""
    trip = get_owned_trip(session, trip_id, user)
    itinerary = get_current_itinerary(session, trip)
    if itinerary is None:
        return {"available": False, "message": "No itinerary committed for this trip yet."}
    return itinerary_to_dict(itinerary)


@router.get("/{trip_id}/itinerary/original")
def get_original(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Return the preserved original itinerary snapshot."""
    trip = get_owned_trip(session, trip_id, user)
    itinerary = get_original_itinerary(session, trip)
    if itinerary is None:
        return {"available": False, "message": "No original itinerary stored for this trip."}
    return itinerary_to_dict(itinerary)


@router.get("/{trip_id}/itinerary/revisions/{revision_number}")
def get_revision_itinerary(
    trip_id: str,
    revision_number: int,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Return one historical itinerary snapshot by revision number."""
    from sqlalchemy import select

    from app.models.itinerary import Itinerary
    from app.core.exceptions import NotFoundError

    trip = get_owned_trip(session, trip_id, user)
    itinerary = session.scalar(
        select(Itinerary).where(
            Itinerary.trip_id == trip.id,
            Itinerary.revision_number == revision_number,
        )
    )
    if itinerary is None:
        raise NotFoundError(f"Revision {revision_number} not found for this trip.")
    return itinerary_to_dict(itinerary)


@router.get("/{trip_id}/itinerary/proposal-preview")
def preview_proposal_from_current(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Rebuild the current itinerary as a structured proposal (debug/preview)."""
    trip = get_owned_trip(session, trip_id, user)
    itinerary = get_current_itinerary(session, trip)
    if itinerary is None:
        return {"available": False}
    proposal = get_itinerary_as_proposal(itinerary)
    return proposal.model_dump(mode="json")


class ManualItineraryUpdateRequest(BaseModel):
    """Payload for persisting manual itinerary edits as a validated revision."""

    days: list[DayPlanProposal] = Field(min_length=1)
    reason: str = Field(default="Manual itinerary update", min_length=1, max_length=500)


@router.put("/{trip_id}/itinerary")
def update_itinerary(
    trip_id: str,
    payload: ManualItineraryUpdateRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Persist manual itinerary edits as a validated new revision."""
    trip = get_owned_trip(session, trip_id, user)
    proposal = ItineraryProposal(days=payload.days, currency=trip.currency)
    proposal.recalculate_costs()

    report = validate_itinerary(
        proposal.days,
        trip.budget,
        trip.currency,
        travelers=trip.travelers,
        accessibility_required=bool(trip.preferences and trip.preferences.accessibility_required),
        trip_start=trip.start_date,
        trip_end=trip.end_date,
    )
    if not report.is_valid:
        raise ValidationError(
            "Updated itinerary failed validation.",
            details={"errors": [e.model_dump() for e in report.errors]},
        )

    itinerary, _revision = commit_new_revision(
        session,
        trip,
        proposal,
        action=RevisionAction.MANUAL_UPDATE,
        reason=payload.reason,
        source=ItinerarySource.MANUAL,
        validation=report.model_dump(mode="json"),
    )
    return itinerary_to_dict(itinerary)
