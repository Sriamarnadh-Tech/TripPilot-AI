"""Revision management: snapshots, atomic commits, optimistic concurrency.

Rules (enforced with PostgreSQL transactions; equivalent semantics on SQLite):
- The ORIGINAL itinerary is preserved forever (role='original').
- Exactly one itinerary per trip has role='accepted' and is_current=True.
- Every accepted change creates a new revision: an Itinerary snapshot plus an
  ItineraryRevision ledger entry, committed atomically.
- Optimistic concurrency: commits and proposal acceptances must carry the
  revision number they were built on; a mismatch raises StaleRevisionError.
- A rejected proposal never touches the accepted itinerary.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import StaleRevisionError
from app.models.itinerary import Itinerary, ItineraryActivity, ItinerarySource
from app.models.itinerary_revision import ItineraryRevision, RevisionAction
from app.core.uuid_utils import parse_uuid
from app.models.trip import Trip
from app.schemas.itinerary import ItineraryProposal

logger = logging.getLogger(__name__)


def _snapshot_activities(session: Session, itinerary: Itinerary, proposal: ItineraryProposal) -> None:
    """Persist all activities of a proposal under an itinerary snapshot."""
    for day in proposal.days:
        for index, activity in enumerate(day.activities):
            row = ItineraryActivity(
                itinerary_id=itinerary.id,
                day_number=day.day_number,
                activity_index=index,
                date=day.date,
                start_time=activity.start_time,
                duration_minutes=activity.duration_minutes,
                title=activity.title,
                category=activity.category,
                description=activity.description,
                estimated_cost=activity.estimated_cost,
                cost_is_estimate=activity.cost_is_estimate,
                place_id=parse_uuid(activity.place_id),
                is_real_place=activity.is_real_place,
                interest_match=activity.interest_match,
                data_source=activity.data_source,
                provenance=activity.provenance,
                opening_hours=activity.opening_hours,
                latitude=activity.latitude,
                longitude=activity.longitude,
                notes=activity.planning_note,
            )
            session.add(row)


def commit_new_revision(
    session: Session,
    trip: Trip,
    proposal: ItineraryProposal,
    *,
    action: RevisionAction,
    reason: str,
    source: ItinerarySource,
    decision_record_id: Optional[str] = None,
    changes: Optional[dict] = None,
    validation: Optional[dict] = None,
    expected_base_revision: Optional[int] = None,
) -> tuple[Itinerary, ItineraryRevision]:
    """Atomically create a new revision: trip bump + snapshot + ledger entry.

    Args:
        expected_base_revision: When given, must equal trip.current_revision_number
            (optimistic concurrency). A mismatch aborts the whole transaction.

    Returns:
        (Itinerary snapshot, ItineraryRevision ledger entry)
    """
    if expected_base_revision is not None and expected_base_revision != trip.current_revision_number:
        raise StaleRevisionError(
            f"Stale revision: trip is at revision {trip.current_revision_number}, "
            f"but the change was built on revision {expected_base_revision}."
        )

    new_revision_number = trip.current_revision_number + 1

    # Deactivate the previous accepted snapshot.
    session.execute(
        update(Itinerary)
        .where(Itinerary.trip_id == trip.id, Itinerary.is_current.is_(True))
        .values(is_current=False, role="historical")
    )

    is_first = new_revision_number == 1
    itinerary = Itinerary(
        trip_id=trip.id,
        revision_number=new_revision_number,
        role="accepted",
        source=source.value,
        validation=validation,
        is_original=is_first,
        is_current=True,
    )
    session.add(itinerary)
    session.flush()

    _snapshot_activities(session, itinerary, proposal)

    revision_entry = ItineraryRevision(
        trip_id=trip.id,
        revision_number=new_revision_number,
        itinerary_id=itinerary.id,
        action=action.value,
        reason=reason[:500],
        decision_record_id=decision_record_id,
        changes=changes,
    )
    session.add(revision_entry)

    trip.current_revision_number = new_revision_number
    session.flush()

    logger.info(
        "Committed revision %s for trip %s (action=%s).",
        new_revision_number, trip.id, action.value,
    )
    return itinerary, revision_entry


def get_current_itinerary(session: Session, trip: Trip) -> Optional[Itinerary]:
    """Return the accepted (current) itinerary snapshot, if any."""
    return session.scalar(
        select(Itinerary).where(
            Itinerary.trip_id == trip.id,
            Itinerary.is_current.is_(True),
        )
    )


def get_original_itinerary(session: Session, trip: Trip) -> Optional[Itinerary]:
    """Return the original itinerary snapshot, if any."""
    return session.scalar(
        select(Itinerary).where(
            Itinerary.trip_id == trip.id,
            Itinerary.is_original.is_(True),
        )
    )


def get_itinerary_as_proposal(itinerary: Itinerary) -> ItineraryProposal:
    """Rebuild an ItineraryProposal from a persisted snapshot."""
    from app.schemas.itinerary import ActivityProposal, DayPlanProposal

    activities_by_day: dict[int, list[ActivityProposal]] = {}
    dates_by_day: dict[int, Any] = {}
    for act in itinerary.activities:
        dates_by_day.setdefault(act.day_number, act.date)
        activities_by_day.setdefault(act.day_number, []).append(
            ActivityProposal(
                day_number=act.day_number,
                date=act.date,
                start_time=act.start_time,
                duration_minutes=act.duration_minutes,
                title=act.title,
                category=act.category,
                description=act.description,
                estimated_cost=act.estimated_cost,
                cost_is_estimate=act.cost_is_estimate,
                place_id=act.place_id,
                is_real_place=act.is_real_place,
                interest_match=act.interest_match,
                data_source=act.data_source,
                provenance=act.provenance or {},
                opening_hours=act.opening_hours,
                latitude=act.latitude,
                longitude=act.longitude,
                planning_note=act.notes,
            )
        )

    days = [
        DayPlanProposal(
            day_number=day_number,
            date=dates_by_day[day_number],
            destination=itinerary.trip.destination if itinerary.trip else "",
            activities=sorted(activities, key=lambda a: a.day_number),
        )
        for day_number, activities in sorted(activities_by_day.items())
    ]
    proposal = ItineraryProposal(
        days=days,
        currency=itinerary.trip.currency if itinerary.trip else "INR",
    )
    proposal.recalculate_costs()
    return proposal


def get_revision_history(session: Session, trip: Trip) -> list[dict[str, Any]]:
    """Return the revision ledger for a trip with snapshot references."""
    entries = session.scalars(
        select(ItineraryRevision)
        .where(ItineraryRevision.trip_id == trip.id)
        .order_by(ItineraryRevision.revision_number)
    )
    history: list[dict[str, Any]] = []
    for entry in entries:
        history.append({
            "revision_number": entry.revision_number,
            "action": entry.action,
            "reason": entry.reason,
            "changes": entry.changes,
            "itinerary_id": str(entry.itinerary_id),
            "committed_at": entry.committed_at.isoformat(),
            "decision_record_id": entry.decision_record_id,
        })
    return history


def itinerary_to_dict(itinerary: Itinerary) -> dict[str, Any]:
    """Serialize an itinerary snapshot to the API shape."""
    activities_by_day: dict[int, list[dict[str, Any]]] = {}
    for act in itinerary.activities:
        activities_by_day.setdefault(act.day_number, []).append({
            "id": str(act.id),
            "day_number": act.day_number,
            "activity_index": act.activity_index,
            "date": act.date.isoformat(),
            "start_time": act.start_time,
            "duration_minutes": act.duration_minutes,
            "title": act.title,
            "category": act.category,
            "description": act.description,
            "estimated_cost": str(act.estimated_cost),
            "cost_is_estimate": act.cost_is_estimate,
            "is_real_place": act.is_real_place,
            "interest_match": act.interest_match,
            "data_source": act.data_source,
            "provenance": act.provenance,
            "opening_hours": act.opening_hours,
            "latitude": act.latitude,
            "longitude": act.longitude,
            "notes": act.notes,
        })

    total = Decimal("0")
    for acts in activities_by_day.values():
        for a in acts:
            total += Decimal(a["estimated_cost"])

    days = [
        {
            "day_number": day_number,
            "activities": sorted(acts, key=lambda a: a["activity_index"]),
            "estimated_daily_cost": str(sum(Decimal(a["estimated_cost"]) for a in acts)),
        }
        for day_number, acts in sorted(activities_by_day.items())
    ]

    return {
        "id": str(itinerary.id),
        "trip_id": str(itinerary.trip_id),
        "revision_number": itinerary.revision_number,
        "role": itinerary.role,
        "source": itinerary.source,
        "is_original": itinerary.is_original,
        "is_current": itinerary.is_current,
        "validation": itinerary.validation,
        "days": days,
        "estimated_total_cost": str(total),
        "currency": itinerary.trip.currency if itinerary.trip else "INR",
    }
