"""Deterministic itinerary generation from discovered places.

The generator consumes real (or clearly-curated) place records, cycles
interests across configurable daily slots, marks every activity's provenance,
and never fabricates venues: activities without a suitable place are labeled
``is_real_place=False`` with an explicit ``planning_note``.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from app.core.config import get_settings
from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal
from app.services.planning.interest_matching import matches_interest

logger = logging.getLogger(__name__)

DEFAULT_INTERESTS = ["history", "food", "nature"]


def _slot_config() -> tuple[list[str], list[int]]:
    """Return configured slot times and durations."""
    settings = get_settings()
    return list(settings.planning_slot_times), list(settings.planning_slot_durations_minutes)


def _costs_for_style(travel_style: str) -> list[float]:
    """Per-slot estimated per-person costs for the travel style."""
    return get_settings().planning_costs_for_style(travel_style)


def generate_itinerary(
    *,
    destination: str,
    start_date: date,
    end_date: date,
    travelers: int,
    travel_style: str,
    interests: list[str],
    places: Optional[list[dict[str, Any]]] = None,
    daily_start_time: Optional[str] = None,
    daily_end_time: Optional[str] = None,
) -> ItineraryProposal:
    """Generate a multi-day itinerary proposal from available places.

    Activities with a matching discovered/curated place are marked
    ``is_real_place=True`` and carry the place's provenance; the rest are
    clearly-labeled illustrative suggestions.
    """
    settings = get_settings()
    slot_times, slot_durations = _slot_config()
    costs = _costs_for_style(travel_style)
    days = (end_date - start_date).days + 1

    valid_interests = [i for i in interests if i in settings_feature_interests()]
    if not valid_interests:
        valid_interests = DEFAULT_INTERESTS

    available = [
        p for p in (places or [])
        if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"].strip()
    ]
    # Prefer closer places when distance data exists.
    available.sort(
        key=lambda p: p.get("distance_km", float("inf"))
        if isinstance(p.get("distance_km"), (int, float)) and p.get("distance_km") is not None
        else float("inf")
    )

    used_place_ids: set[str] = set()
    result_days: list[DayPlanProposal] = []

    for day_number in range(1, days + 1):
        selected_interests = [
            valid_interests[(day_number + idx - 1) % len(valid_interests)]
            for idx in range(len(slot_times))
        ]
        activities: list[ActivityProposal] = []

        for index in range(len(slot_times)):
            interest = selected_interests[index]
            candidates = [
                p for p in available
                if not (p.get("provider_place_id") and p["provider_place_id"] in used_place_ids)
                or not p.get("provider_place_id")
            ]
            matched = next((p for p in candidates if matches_interest(p, interest)), None)
            if matched is None and candidates:
                # Prefer any real discovered place of the right broad type over illustrative placeholders.
                if interest == "food":
                    matched = next((p for p in candidates if p.get("category") in ("restaurant", "cafe")), None)
                else:
                    matched = next((p for p in candidates if p.get("category") not in ("restaurant", "cafe")), None) or candidates[0]

            slot_cost = Decimal(str(costs[index % len(costs)])) * travelers

            if matched is not None:
                place_id = matched.get("provider_place_id")
                if place_id:
                    used_place_ids.add(place_id)
                activity = ActivityProposal(
                    day_number=day_number,
                    date=start_date + timedelta(days=day_number - 1),
                    start_time=slot_times[index],
                    duration_minutes=slot_durations[index],
                    title=matched["name"],
                    category=matched.get("category") or "attraction",
                    description=matched.get("description"),
                    estimated_cost=slot_cost,
                    cost_is_estimate=True,
                    place_id=matched.get("place_id"),
                    place_provider=matched.get("provider"),
                    place_provider_id=matched.get("provider_place_id"),
                    is_real_place=matched.get("verification_status", "provider_live") != "curated"
                    or matched.get("provider") == "curated_catalog",
                    interest_match=interest,
                    data_source=matched.get("source_attribution") or matched.get("provider"),
                    provenance={
                        "provider": matched.get("provider"),
                        "provider_place_id": matched.get("provider_place_id"),
                        "verification_status": matched.get("verification_status"),
                        "source_attribution": matched.get("source_attribution"),
                    },
                    opening_hours=matched.get("opening_hours"),
                    latitude=matched.get("latitude"),
                    longitude=matched.get("longitude"),
                )
            else:
                activity = ActivityProposal(
                    day_number=day_number,
                    date=start_date + timedelta(days=day_number - 1),
                    start_time=slot_times[index],
                    duration_minutes=slot_durations[index],
                    title=f"{interest.title()} experience (illustrative)",
                    category="illustrative",
                    description=f"Curated {interest} experience planned for {destination}.",
                    estimated_cost=slot_cost,
                    cost_is_estimate=True,
                    is_real_place=False,
                    interest_match=interest,
                    data_source="Trip Pilot AI template",
                    provenance={"kind": "illustrative"},
                    planning_note=(
                        "No discovered place matched this interest. This is an "
                        "illustrative activity, not a verified venue."
                    ),
                )
            activities.append(activity)

        result_days.append(
            DayPlanProposal(
                day_number=day_number,
                date=start_date + timedelta(days=day_number - 1),
                destination=destination,
                activities=activities,
            )
        )

    proposal = ItineraryProposal(
        days=result_days,
        currency="INR",
        notes=[
            "Costs are heuristic per-person estimates by travel style, not live prices.",
            "Activities without a matching discovered place are illustrative and clearly labeled.",
        ],
    )
    proposal.recalculate_costs()
    return proposal


def settings_feature_interests() -> tuple[str, ...]:
    """Recognized interest keys (business vocabulary, deliberately in code)."""
    return ("nature", "adventure", "history", "food", "shopping", "relaxation")
