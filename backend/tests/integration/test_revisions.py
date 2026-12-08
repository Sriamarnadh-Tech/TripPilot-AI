"""Revision service concurrency and history integration tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.models.itinerary import ItinerarySource
from app.models.itinerary_revision import RevisionAction
from app.models.trip import Trip
from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal
from app.schemas.trip import TripPreferenceIn
from app.services.revision.revision_service import (
    commit_new_revision,
    get_current_itinerary,
    get_original_itinerary,
    get_revision_history,
    itinerary_to_dict,
)


def _trip(db_session) -> Trip:
    from app.models.user import User

    user = User(email="rev@example.com", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    trip = Trip(
        user_id=user.id,
        destination="Jaipur",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 2),
        budget=Decimal("10000"),
        currency="INR",
        travelers=1,
        preferences=TripPreferenceIn().model_dump() and None,
    )
    trip.preferences = None
    db_session.add(trip)
    db_session.flush()
    return trip


def _proposal(cost="500") -> ItineraryProposal:
    proposal = ItineraryProposal(
        days=[
            DayPlanProposal(
                day_number=1,
                date=date(2026, 3, 1),
                destination="Jaipur",
                activities=[
                    ActivityProposal(
                        day_number=1, date=date(2026, 3, 1), start_time="09:00",
                        duration_minutes=120, title="Day One Activity",
                        estimated_cost=Decimal(cost),
                    )
                ],
            )
        ]
    )
    proposal.recalculate_costs()
    return proposal


def test_commit_creates_revision_and_preserves_original(db_session):
    trip = _trip(db_session)
    first, entry1 = commit_new_revision(
        db_session, trip, _proposal("500"),
        action=RevisionAction.INITIAL_PLAN, reason="initial",
        source=ItinerarySource.DETERMINISTIC_INITIAL,
    )
    assert entry1.revision_number == 1
    assert first.is_original and first.is_current

    second, entry2 = commit_new_revision(
        db_session, trip, _proposal("700"),
        action=RevisionAction.MANUAL_UPDATE, reason="tweak",
        source=ItinerarySource.MANUAL,
    )
    assert entry2.revision_number == 2
    assert second.is_current and not second.is_original

    original = get_original_itinerary(db_session, trip)
    current = get_current_itinerary(db_session, trip)
    assert original.revision_number == 1
    assert current.revision_number == 2
    assert itinerary_to_dict(current)["estimated_total_cost"] == "700.00"


def test_stale_revision_rejected(db_session):
    trip = _trip(db_session)
    commit_new_revision(
        db_session, trip, _proposal(),
        action=RevisionAction.INITIAL_PLAN, reason="initial",
        source=ItinerarySource.DETERMINISTIC_INITIAL,
    )
    with pytest.raises(Exception) as excinfo:
        commit_new_revision(
            db_session, trip, _proposal(),
            action=RevisionAction.MANUAL_UPDATE, reason="stale",
            source=ItinerarySource.MANUAL,
            expected_base_revision=0,  # trip is now at revision 1
        )
    assert "Stale revision" in str(excinfo.value)


def test_history_is_ordered(db_session):
    trip = _trip(db_session)
    for i in range(3):
        commit_new_revision(
            db_session, trip, _proposal(str(100 * (i + 1))),
            action=RevisionAction.INITIAL_PLAN if i == 0 else RevisionAction.MANUAL_UPDATE,
            reason=f"step {i}",
            source=ItinerarySource.MANUAL,
        )
    history = get_revision_history(db_session, trip)
    assert [h["revision_number"] for h in history] == [1, 2, 3]
