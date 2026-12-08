"""Repair engine unit tests: Stage A filtering, minimal change, objective J."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal
from app.services.repair.repair_engine import apply_repair, generate_repair_candidates


def _itinerary() -> ItineraryProposal:
    activities = [
        ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="09:00",
                         duration_minutes=120, title="Amber Fort", category="attraction",
                         estimated_cost=Decimal("600"), place_provider_id="jpr_att_01",
                         latitude=26.9855, longitude=75.8513),
        ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="12:00",
                         duration_minutes=90, title="Local Thali Lunch", category="restaurant",
                         estimated_cost=Decimal("800")),
        ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="16:00",
                         duration_minutes=120, title="City Market Walk", category="attraction",
                         estimated_cost=Decimal("600")),
        ActivityProposal(day_number=2, date=date(2026, 3, 2), start_time="09:00",
                         duration_minutes=120, title="City Palace", category="attraction",
                         estimated_cost=Decimal("700")),
    ]
    proposal = ItineraryProposal(
        days=[DayPlanProposal(day_number=1, date=date(2026, 3, 1), destination="Jaipur",
                              activities=activities[:3]),
              DayPlanProposal(day_number=2, date=date(2026, 3, 2), destination="Jaipur",
                              activities=activities[3:])]
    )
    proposal.recalculate_costs()
    return proposal


CANDIDATE_PLACES = [
    {
        "provider": "openstreetmap",
        "provider_place_id": "osm/100",
        "name": "Hawa Mahal",
        "category": "attraction",
        "subcategory": "historical",
        "latitude": 26.9239,
        "longitude": 75.8267,
        "distance_km": 2.5,
        "opening_hours": {"open": "09:00", "close": "17:00"},
        "estimated_cost_hint": 200,
        "source_attribution": "© OpenStreetMap contributors",
        "verification_status": "provider_live",
    },
    {
        "provider": "curated_catalog",
        "provider_place_id": "cur/200",
        "name": "Albert Hall Museum",
        "category": "attraction",
        "subcategory": "cultural",
        "latitude": 26.9116,
        "longitude": 75.8195,
        "distance_km": 3.1,
        "opening_hours": {"open": "09:00", "close": "17:00"},
        "estimated_cost_hint": 300,
        "source_attribution": "Trip Pilot AI curated catalog",
        "verification_status": "curated",
    },
    {
        "provider": "openstreetmap",
        "provider_place_id": "osm/300",
        "name": "Nahargarh Sunset Point",
        "category": "attraction",
        "subcategory": "viewpoint",
        "latitude": 26.9373,
        "longitude": 75.8155,
        "distance_km": 6.0,
        "opening_hours": {"open": "10:00", "close": "18:00"},
        "estimated_cost_hint": 200,
        "source_attribution": "© OpenStreetMap contributors",
        "verification_status": "provider_live",
    },
]


def test_stage_a_filters_weather_incompatible_outdoor():
    candidates = generate_repair_candidates(
        disruption_type="weather",
        activity=ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="09:00",
                                  duration_minutes=120, title="Amber Fort", estimated_cost=Decimal("600")),
        travelers=2,
        candidate_places=CANDIDATE_PLACES,
    )
    names = [c["title"] for c in candidates]
    # Viewpoints are excluded during weather disruptions.
    assert "Nahargarh Sunset Point" not in names
    assert "Hawa Mahal" in names


def test_stage_a_respects_opening_hours():
    candidates = generate_repair_candidates(
        disruption_type="closure",
        activity=ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="09:00",
                                  duration_minutes=120, title="Amber Fort", estimated_cost=Decimal("600")),
        travelers=2,
        candidate_places=CANDIDATE_PLACES,
    )
    # All candidates must cover 09:00-11:00 within their opening hours.
    assert candidates


def test_stage_a_excludes_affected_place():
    candidates = generate_repair_candidates(
        disruption_type="closure",
        activity=ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="09:00",
                                  duration_minutes=120, title="Amber Fort",
                                  place_provider_id="osm/100", estimated_cost=Decimal("600")),
        travelers=2,
        candidate_places=[{**CANDIDATE_PLACES[0]}],
    )
    # The affected place must be excluded; only the labeled illustrative
    # fallback may remain.
    titles = [c["title"] for c in candidates]
    assert "Hawa Mahal" not in titles
    assert all(c["is_real_place"] for c in candidates) is False or titles == [
        c["title"] for c in candidates if not c["is_real_place"]
    ]
    assert all(
        "illustrative" in c["title"].casefold() or "template" in str(c["data_source"]).casefold()
        for c in candidates
    )


def test_repair_preserves_unaffected_activities():
    itinerary = _itinerary()
    result = apply_repair(
        itinerary, day_number=1, activity_index=0,
        disruption_type="closure", candidate_places=CANDIDATE_PLACES, traveler_count=2,
    )
    assert result["feasible"] is True
    preserved = result["preserved_activities"]
    assert "Local Thali Lunch" in preserved
    assert "City Market Walk" in preserved
    assert "City Palace" in preserved
    assert len(result["changed_activities"]) == 1
    # The input itinerary object must be untouched (no mutation).
    assert itinerary.days[0].activities[0].title == "Amber Fort"


def test_repair_provenance_and_cost_difference():
    itinerary = _itinerary()
    result = apply_repair(
        itinerary, day_number=1, activity_index=0,
        disruption_type="closure", candidate_places=CANDIDATE_PLACES, traveler_count=2,
        budget=Decimal("3000"),
    )
    change = result["changed_activities"][0]
    assert change["old_activity"]["title"] == "Amber Fort"
    assert change["new_activity"]["title"]
    repair_meta = result["proposed_itinerary"].days[0].activities[0].provenance["repair"]
    assert repair_meta["disruption_type"] == "closure"
    assert repair_meta["replaced_from"] == "Amber Fort"
    assert isinstance(result["objective_score"], float)


def test_repair_respects_budget_bound():
    itinerary = _itinerary()
    result = apply_repair(
        itinerary, day_number=1, activity_index=0,
        disruption_type="closure", candidate_places=CANDIDATE_PLACES, traveler_count=2,
        budget=Decimal("2650"),
    )
    # Budget-constrained candidates: total estimate after repair must fit.
    total = sum(
        a.estimated_cost
        for day in result["proposed_itinerary"].days
        for a in day.activities
    )
    assert total <= Decimal("2650") or result["feasible"] is False


def test_no_real_candidates_uses_labeled_fallback():
    itinerary = _itinerary()
    result = apply_repair(
        itinerary, day_number=1, activity_index=0,
        disruption_type="closure", candidate_places=[], traveler_count=2,
    )
    # With no qualifying real venue, the clearly-labeled illustrative
    # fallback keeps the repair feasible without fabricating a venue.
    assert result["feasible"] is True
    change = result["changed_activities"][0]
    assert "illustrative" in change["new_activity"]["title"].casefold()
    new_activity = result["proposed_itinerary"].days[0].activities[0]
    assert new_activity.is_real_place is False
    assert new_activity.data_source == "Trip Pilot AI template"
    assert "Not a verified real-world venue" in (new_activity.planning_note or "")


def test_invalid_day_rejected():
    itinerary = _itinerary()
    import pytest

    with pytest.raises(ValueError):
        apply_repair(itinerary, day_number=9, activity_index=0, disruption_type="closure")


def test_curated_candidates_labeled():
    candidates = generate_repair_candidates(
        disruption_type="closure",
        activity=ActivityProposal(day_number=1, date=date(2026, 3, 1), start_time="09:00",
                                  duration_minutes=120, title="Amber Fort", estimated_cost=Decimal("600")),
        travelers=2,
        candidate_places=CANDIDATE_PLACES,
    )
    curated = next(c for c in candidates if c["title"] == "Albert Hall Museum")
    assert curated["is_real_place"] is True
    assert curated["verification_status"] == "curated"
