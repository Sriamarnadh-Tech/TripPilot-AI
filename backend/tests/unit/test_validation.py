"""Validation engine and deterministic planner unit tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationError
from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal
from app.services.budget.service import repair_itinerary_budget
from app.services.planning.generator import generate_itinerary
from app.services.validation.engine import check_opening_hours, validate_itinerary


def _activity(day=1, index=0, start="09:00", duration=120, cost="500", title="Activity"):
    return ActivityProposal(
        day_number=day,
        date=date(2026, 3, day),
        start_time=start,
        duration_minutes=duration,
        title=title,
        estimated_cost=Decimal(cost),
    )


def _proposal(activities: list[ActivityProposal]) -> ItineraryProposal:
    day_numbers = sorted({a.day_number for a in activities})
    days = [
        DayPlanProposal(
            day_number=n,
            date=date(2026, 3, n),
            destination="Test",
            activities=[a for a in activities if a.day_number == n],
        )
        for n in day_numbers
    ]
    proposal = ItineraryProposal(days=days)
    proposal.recalculate_costs()
    return proposal


def test_valid_itinerary_passes():
    proposal = _proposal([
        _activity(day=1, index=0),
        _activity(day=1, index=1, start="12:00"),
    ])
    report = validate_itinerary(proposal.days, Decimal("2000"), "INR")
    assert report.is_valid
    assert report.estimated_total_cost == Decimal("1000")
    assert report.remaining_budget == Decimal("1000")


def test_validate_accepts_itinerary_proposal_directly():
    proposal = _proposal([_activity(day=1, index=0)])
    report = validate_itinerary(proposal, Decimal("2000"), "INR")
    assert report.is_valid


def test_budget_accepts_float_input():
    proposal = _proposal([_activity(day=1, index=0, cost="500")])
    report = validate_itinerary(proposal.days, 2000.0, "INR")
    assert report.is_valid
    assert report.remaining_budget == Decimal("1500")


def test_overlapping_activities_detected():
    proposal = _proposal([
        _activity(day=1, index=0, start="09:00", duration=120),
        _activity(day=1, index=1, start="10:00", duration=120),
    ])
    report = validate_itinerary(proposal.days, None, "INR")
    assert not report.is_valid
    assert any(e.code == "OVERLAPPING_ACTIVITIES" for e in report.errors)


def test_invalid_start_time_detected():
    proposal = _proposal([_activity(start="25:00")])
    report = validate_itinerary(proposal.days, None, "INR")
    assert any(e.code == "INVALID_START_TIME" for e in report.errors)


def test_invalid_duration_detected():
    # model_construct bypasses schema validation so the engine's own
    # duration check can be exercised directly.
    raw = _activity()
    bad = raw.model_construct(**{**raw.model_dump(exclude={"date", "estimated_cost"}),
                                 "duration_minutes": 0,
                                 "date": raw.date,
                                 "estimated_cost": raw.estimated_cost})
    proposal = _proposal([bad])
    report = validate_itinerary(proposal.days, None, "INR")
    assert any(e.code == "INVALID_DURATION" for e in report.errors)


def test_budget_exceeded_detected():
    proposal = _proposal([
        _activity(cost="1500"),
        _activity(index=1, start="12:00", cost="1500"),
    ])
    report = validate_itinerary(proposal.days, Decimal("2000"), "INR")
    assert any(e.code == "BUDGET_EXCEEDED" for e in report.errors)


def test_travel_gap_infeasibility():
    proposal = _proposal([
        _activity(day=1, index=0, start="09:00", duration=120),
        _activity(day=1, index=1, start="10:30", duration=60),
    ])
    report = validate_itinerary(
        proposal.days, None, "INR",
        travel_gaps={(1, 1): 90},  # 90 minutes travel needed before activity 1
    )
    assert any(e.code == "TRAVEL_TIME_INFEASIBLE" for e in report.errors)


def test_travel_gap_feasible_passes():
    proposal = _proposal([
        _activity(day=1, index=0, start="09:00", duration=60),
        _activity(day=1, index=1, start="11:00", duration=60),
    ])
    report = validate_itinerary(
        proposal.days, None, "INR",
        travel_gaps={(1, 1): 60},
    )
    assert report.is_valid


def test_activity_date_outside_trip_window():
    proposal = _proposal([_activity(day=1)])
    report = validate_itinerary(
        proposal.days, None, "INR", trip_start=date(2026, 4, 1), trip_end=date(2026, 4, 5)
    )
    assert any(e.code == "ACTIVITY_DATE_OUT_OF_TRIP" for e in report.errors)


def test_unverified_live_data_warning_present():
    proposal = _proposal([_activity(day=1)])
    report = validate_itinerary(proposal.days, None, "INR")
    assert any(w.code == "UNVERIFIED_LIVE_DATA" for w in report.warnings)


def test_opening_hours_check():
    hours = {"open": "09:00", "close": "17:00"}
    assert check_opening_hours("09:00", 120, hours)
    assert not check_opening_hours("16:00", 120, hours)
    # Unknown hours always pass.
    assert check_opening_hours("16:00", 120, None)
    assert check_opening_hours("16:00", 120, {"raw": "Mo-Su 09:00-17:00"})


def test_generator_uses_real_places_and_marks_them():
    places = [
        {
            "provider": "openstreetmap",
            "provider_place_id": "node/1",
            "name": "Old Fort",
            "category": "attraction",
            "subcategory": "historical",
            "latitude": 26.9,
            "longitude": 75.8,
            "distance_km": 1.2,
            "opening_hours": {"open": "09:00", "close": "17:00"},
            "source_attribution": "© OpenStreetMap contributors",
            "verification_status": "provider_live",
        }
    ]
    proposal = generate_itinerary(
        destination="Testville",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 2),
        travelers=2,
        travel_style="balanced",
        interests=["history"],
        places=places,
    )
    first = proposal.days[0].activities[0]
    assert first.is_real_place is True
    assert first.title == "Old Fort"
    assert first.provenance["provider"] == "openstreetmap"
    assert first.interest_match == "history"


def test_generator_marks_illustrative_without_places():
    proposal = generate_itinerary(
        destination="Nowhere",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 1),
        travelers=1,
        travel_style="balanced",
        interests=["relaxation"],
        places=[],
    )
    activity = proposal.days[0].activities[0]
    assert activity.is_real_place is False
    assert "illustrative" in activity.title.lower()
    assert activity.planning_note


def test_budget_repair_reduces_costs_to_fit():
    proposal = _proposal([
        _activity(day=1, index=0, cost="1000"),
        _activity(day=1, index=1, start="12:00", cost="800"),
        _activity(day=2, index=0, cost="900"),
    ])
    adjusted, changes = repair_itinerary_budget(proposal, Decimal("2000"))
    total = sum(a.estimated_cost for d in adjusted.days for a in d.activities)
    assert total <= Decimal("2000")
    assert changes  # adjustments recorded


def test_budget_repair_impossible_raises():
    proposal = _proposal([
        _activity(day=1, index=0, cost="100"),
        _activity(day=1, index=1, start="12:00", cost="100"),
    ])
    with pytest.raises(ValidationError):
        repair_itinerary_budget(proposal, Decimal("50"))
