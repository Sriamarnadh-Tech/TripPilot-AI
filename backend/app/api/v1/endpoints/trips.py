"""Trip endpoints: CRUD plus deterministic initial planning."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Query, status

from app.core.dependencies import CurrentUser, SessionDep
from app.models.itinerary import ItinerarySource
from app.models.itinerary_revision import RevisionAction
from app.schemas.itinerary import ItineraryProposal
from app.schemas.trip import TripCreate, TripOut, TripUpdate
from app.services.budget.service import repair_itinerary_budget
from app.services.discovery.place_store import attach_place_ids, upsert_discovered_places
from app.services.discovery.service import discover_places_with_curated_fallback
from app.services.planning.generator import generate_itinerary
from app.services.revision.revision_service import commit_new_revision
from app.services.trip import trip_service
from app.services.validation.engine import validate_itinerary

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("", response_model=TripOut, status_code=status.HTTP_201_CREATED)
async def create_trip(payload: TripCreate, user: CurrentUser, session: SessionDep) -> TripOut:
    """Create a trip and generate its initial itinerary (revision 0).

    Planning uses live place discovery (OpenStreetMap/Overpass or Geoapify);
    when providers are unavailable, clearly-labeled curated records are used.
    Activities that match no place are labeled illustrative.
    """
    trip = trip_service.create_trip(session, user, payload)

    discovery = await discover_places_with_curated_fallback(
        trip.destination,
        category="both",
        radius_m=None,
        limit=30,
    )
    discovered = discovery.get("places", []) if discovery.get("success") else []
    if discovered:
        mapping = upsert_discovered_places(session, discovered)
        attach_place_ids(discovered, mapping)

    proposal = generate_itinerary(
        destination=trip.destination,
        start_date=trip.start_date,
        end_date=trip.end_date,
        travelers=trip.travelers,
        travel_style=(trip.preferences.travel_style if trip.preferences else "balanced"),
        interests=[i.value for i in payload.preferences.interests] if hasattr(payload.preferences, "interests") else list(payload.preferences.interests),
        places=discovered,
    )

    report = validate_itinerary(
        proposal.days,
        trip.budget,
        trip.currency,
        travelers=trip.travelers,
        accessibility_required=bool(trip.preferences and trip.preferences.accessibility_required),
        trip_start=trip.start_date,
        trip_end=trip.end_date,
    )
    budget_adjusted = False
    if not report.is_valid and any(e.code == "BUDGET_EXCEEDED" for e in report.errors):
        try:
            proposal, _changes = repair_itinerary_budget(proposal, trip.budget)
            report = validate_itinerary(
                proposal.days,
                trip.budget,
                trip.currency,
                travelers=trip.travelers,
                accessibility_required=bool(trip.preferences and trip.preferences.accessibility_required),
                trip_start=trip.start_date,
                trip_end=trip.end_date,
            )
            budget_adjusted = True
        except Exception as exc:  # noqa: BLE001 - reported below via validation state
            logger.info("Budget accommodation failed: %s", exc)

    if not report.is_valid:
        from app.core.exceptions import ValidationError

        raise ValidationError(
            "Generated itinerary failed validation.",
            details={"errors": [e.model_dump() for e in report.errors]},
        )

    commit_new_revision(
        session,
        trip,
        proposal,
        action=RevisionAction.INITIAL_PLAN,
        reason="Initial itinerary generated and validated.",
        source=ItinerarySource.DETERMINISTIC_INITIAL,
        validation=report.model_dump(mode="json"),
    )

    trip.destination_resolved = discovery.get("resolved_location")
    trip.destination_latitude = (
        discovery.get("center", {}).get("lat") if discovery.get("center") else None
    )
    trip.destination_longitude = (
        discovery.get("center", {}).get("lon") if discovery.get("center") else None
    )
    session.flush()

    out = TripOut.model_validate(trip)
    logger.info(
        "Trip %s created: %s places discovered (%s provider), budget_adjusted=%s.",
        trip.id, len(discovered), discovery.get("provider"), budget_adjusted,
    )
    return out


@router.get("", response_model=list[TripOut])
def list_trips(
    user: CurrentUser,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TripOut]:
    """List the authenticated user's trips."""
    trips = trip_service.list_trips(session, user, limit=limit, offset=offset)
    return [TripOut.model_validate(t) for t in trips]


@router.get("/{trip_id}", response_model=TripOut)
def get_trip(trip_id: str, user: CurrentUser, session: SessionDep) -> TripOut:
    """Retrieve a trip owned by the authenticated user."""
    trip = trip_service.get_owned_trip(session, trip_id, user)
    return TripOut.model_validate(trip)


@router.patch("/{trip_id}", response_model=TripOut)
def update_trip(trip_id: str, payload: TripUpdate, user: CurrentUser, session: SessionDep) -> TripOut:
    """Update trip attributes (ownership enforced)."""
    trip = trip_service.get_owned_trip(session, trip_id, user)
    updated = trip_service.update_trip(session, trip, payload)
    return TripOut.model_validate(updated)


@router.delete("/{trip_id}")
def delete_trip(
    trip_id: str,
    user: CurrentUser,
    session: SessionDep,
    hard: bool = Query(default=False, description="Hard-delete the trip instead of archiving."),
) -> dict[str, object]:
    """Archive (default) or hard-delete a trip."""
    trip = trip_service.get_owned_trip(session, trip_id, user)
    if hard:
        trip_service.delete_trip(session, trip)
        return {"success": True, "deleted": True, "trip_id": trip_id}
    archived = trip_service.archive_trip(session, trip)
    return {
        "success": True,
        "archived": True,
        "trip_id": str(archived.id),
        "status": archived.status,
    }
