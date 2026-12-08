"""Minimal-change itinerary repair engine.

Two-stage evidence-gated repair (preserved from the reference implementation):
    Stage A — candidate generation: filters replacement candidates by
              disruption compatibility, opening hours, and budget bounds.
    Stage B  — optimization objective
              J(a_new) = λ1·ChangeCost + λ2·PreferencePenalty
                       + λ3·TravelPenalty + λ4·BudgetPenalty
              (weights from configuration).

Unaffected activities and days remain strictly invariant. The engine NEVER
mutates the accepted itinerary — it returns a full diagnostic preview for the
approval workflow. A repair agent may choose among Stage-A candidates, but the
change is applied deterministically and revalidated here.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Optional

from app.core.config import get_settings
from app.schemas.itinerary import ActivityProposal, ItineraryProposal
from app.services.validation.engine import check_opening_hours, validate_itinerary

logger = logging.getLogger(__name__)

WEATHER_INCOMPATIBLE_CATEGORIES = frozenset(
    {"outdoor", "beach", "park", "viewpoint", "nature", "adventure"}
)

# Last-resort illustrative candidates used ONLY when no discovered place
# qualifies. They are never presented as verified venues: is_real_place=False,
# template data source, explicit planning note.
ILLUSTRATIVE_FALLBACKS: dict[str, dict[str, object]] = {
    "weather": {
        "title": "Indoor cultural activity (weather alternative)",
        "category": "indoor", "estimated_cost_hint": 250,
    },
    "closure": {
        "title": "Alternative local attraction (illustrative)",
        "category": "attraction", "estimated_cost_hint": 200,
    },
    "transport": {
        "title": "Nearby walkable activity (illustrative)",
        "category": "attraction", "estimated_cost_hint": 225,
    },
    "reopening": {
        "title": "Revisit the reopened venue slot (illustrative)",
        "category": "attraction", "estimated_cost_hint": 200,
    },
    "road_accessibility": {
        "title": "Accessible-route venue (illustrative)",
        "category": "attraction", "estimated_cost_hint": 175,
    },
    "schedule_change": {
        "title": "Flexible rescheduled activity (illustrative)",
        "category": "illustrative", "estimated_cost_hint": 150,
    },
    "budget_change": {
        "title": "Low-cost local discovery (illustrative)",
        "category": "illustrative", "estimated_cost_hint": 75,
    },
    "other": {
        "title": "Flexible replacement activity (illustrative)",
        "category": "illustrative", "estimated_cost_hint": 150,
    },
}


def generate_repair_candidates(
    disruption_type: str,
    activity: ActivityProposal,
    travelers: int,
    candidate_places: Optional[list[dict[str, Any]]] = None,
    max_cost: Optional[Decimal] = None,
) -> list[dict[str, Any]]:
    """Stage A: generate feasible replacement candidates.

    Real discovered/curated places are filtered for:
    - weather compatibility (outdoor venues excluded during weather disruptions)
    - opening-hour compatibility with the affected slot
    - total estimated cost within the budget bound
    - not being the affected venue itself
    """
    candidates: list[dict[str, Any]] = []
    old_title = activity.title

    for place in candidate_places or []:
        if not isinstance(place, dict):
            continue
        name = str(place.get("name", "")).strip()
        if not name:
            continue
        if name.casefold() == old_title.casefold():
            continue
        if place.get("provider_place_id") and place.get("provider_place_id") == activity.place_provider_id:
            continue

        category = str(place.get("category", "")).casefold()
        subcategory = str(place.get("subcategory", "")).casefold()

        if disruption_type == "weather":
            if category in WEATHER_INCOMPATIBLE_CATEGORIES or subcategory in ("viewpoint", "nature"):
                continue

        cost_per_person = place.get("estimated_cost_hint")
        total_cost = (
            Decimal(str(cost_per_person)) * travelers
            if cost_per_person is not None
            else Decimal(str(activity.estimated_cost))
        )
        if max_cost is not None and total_cost > max_cost:
            continue

        hours = place.get("opening_hours")
        if hours and not check_opening_hours(activity.start_time, activity.duration_minutes, hours):
            continue

        candidates.append({
            "title": name,
            "category": place.get("category", "attraction"),
            "subcategory": place.get("subcategory"),
            "estimated_cost": total_cost,
            "cost_is_estimate": True,
            "is_real_place": place.get("verification_status", "provider_live") != "curated"
            or place.get("provider") == "curated_catalog",
            "place_provider": place.get("provider"),
            "place_provider_id": place.get("provider_place_id"),
            "place_id": place.get("place_id"),
            "latitude": place.get("latitude"),
            "longitude": place.get("longitude"),
            "data_source": place.get("source_attribution") or place.get("provider", "Discovered Places"),
            "planning_note": f"Discovered replacement candidate matching {disruption_type} criteria.",
            "description": place.get("description"),
            "opening_hours": place.get("opening_hours"),
            "address": place.get("address"),
            "distance_km": place.get("distance_km"),
            "verification_status": place.get("verification_status", "provider_live"),
        })

    # Last resort: one illustrative fallback per disruption type, appended so
    # real venues always outrank it in the objective J scoring.
    fallback = ILLUSTRATIVE_FALLBACKS.get(disruption_type)
    if fallback is not None:
        fallback_cost = Decimal(str(fallback["estimated_cost_hint"])) * travelers
        if max_cost is None or fallback_cost <= max_cost:
            candidates.append({
                "title": str(fallback["title"]),
                "category": str(fallback["category"]),
                "estimated_cost": fallback_cost,
                "cost_is_estimate": True,
                "is_real_place": False,
                "place_provider": "template",
                "place_provider_id": None,
                "place_id": None,
                "latitude": None,
                "longitude": None,
                "data_source": "Trip Pilot AI template",
                "planning_note": (
                    f"Illustrative fallback for {disruption_type} disruption; no "
                    "discovered venue qualified. Not a verified real-world venue."
                ),
                "description": None,
                "opening_hours": None,
                "address": None,
                "distance_km": None,
                "verification_status": "unverified",
            })

    return candidates


def _objective_score(
    candidate: dict[str, Any],
    old_cost: Decimal,
    current_total: Decimal,
    budget: Optional[Decimal],
    weights: dict[str, float],
) -> float:
    """Evaluate J = λ1·ChangeCost + λ2·Preference + λ3·Travel + λ4·Budget."""
    change_cost = 1.0  # a single-activity change
    pref_penalty = 0.2 if candidate.get("is_real_place") else 0.5
    travel_penalty = 0.1
    if candidate.get("distance_km") is not None:
        travel_penalty = min(1.0, float(candidate["distance_km"]) / 10.0)

    cost_diff = Decimal(str(candidate["estimated_cost"])) - old_cost
    new_total = current_total + cost_diff
    budget_penalty = 0.0
    if budget is not None:
        if new_total > budget:
            budget_penalty = float((new_total - budget) / max(Decimal("1"), budget)) * 10.0
        else:
            budget_penalty = float(max(Decimal("0"), cost_diff) / max(Decimal("1"), budget))

    return (
        weights["change_cost"] * change_cost
        + weights["preference_penalty"] * pref_penalty
        + weights["travel_penalty"] * travel_penalty
        + weights["budget_penalty"] * budget_penalty
    )


def apply_repair(
    itinerary: ItineraryProposal,
    *,
    day_number: int,
    activity_index: int,
    chosen: Optional[dict[str, Any]] = None,
    disruption_type: str = "other",
    explanation_note: str = "",
    accessibility_required: bool = False,
    interests: Optional[list[str]] = None,
    traveler_count: int = 1,
    candidate_places: Optional[list[dict[str, Any]]] = None,
    budget: Optional[Decimal] = None,
) -> dict[str, Any]:
    """Apply a minimal-change repair and return the full diagnostic preview.

    Args:
        itinerary: The accepted itinerary proposal (never mutated).
        day_number: 1-based affected day.
        activity_index: 0-based affected activity index within that day.
        chosen: The selected Stage-A candidate. When None, the deterministic
            objective-J minimum is used.
        disruption_type: Type of disruption driving the repair.
        explanation_note: Optional explanation to embed in the preview.

    Returns:
        Dict with feasible flag, proposed itinerary, change list, preserved
        activities, cost difference, objective score, and validation report.
    """
    settings = get_settings()
    if day_number < 1 or day_number > len(itinerary.days):
        raise ValueError("affected_day is outside the trip.")
    day = itinerary.days[day_number - 1]
    if activity_index < 0 or activity_index >= len(day.activities):
        raise ValueError("Invalid activity index.")

    target = day.activities[activity_index]
    old_title = target.title
    old_cost = target.estimated_cost

    current_total = Decimal("0")
    for d in itinerary.days:
        for a in d.activities:
            current_total += a.estimated_cost

    candidates = generate_repair_candidates(
        disruption_type=disruption_type,
        activity=target,
        travelers=traveler_count,
        candidate_places=candidate_places,
        max_cost=budget,
    )

    if not candidates:
        return {
            "feasible": False,
            "proposed_itinerary": itinerary,
            "changed_activities": [],
            "preserved_activities": [
                a.title for d in itinerary.days for a in d.activities
            ],
            "estimated_cost_difference": Decimal("0"),
            "objective_score": None,
            "validation": None,
            "explanation": (
                f"No feasible replacement candidates found for '{old_title}' on day "
                f"{day_number} under the given constraints."
            ),
        }

    weights = settings.repair_weights
    best_index: Optional[int] = None
    best_score = float("inf")
    scores: list[float] = []
    for i, cand in enumerate(candidates):
        score = _objective_score(cand, old_cost, current_total, budget, weights)
        scores.append(round(score, 4))
        if score < best_score:
            best_score = score
            best_index = i

    if chosen is not None:
        # The agent selected a candidate; apply it but keep the deterministic
        # score bookkeeping transparent.
        selected_index = next(
            (
                i for i, c in enumerate(candidates)
                if c.get("place_provider_id") == chosen.get("place_provider_id")
                or c.get("title") == chosen.get("title")
            ),
            best_index,
        )
        if selected_index is None:
            selected_index = best_index
    else:
        selected_index = best_index

    winner = candidates[selected_index]  # type: ignore[index]

    # Build the proposed itinerary as a copy — the accepted itinerary object
    # passed in stays untouched.
    proposed = itinerary.model_copy(deep=True)
    target2 = proposed.days[day_number - 1].activities[activity_index]
    applied_cost = Decimal(str(winner["estimated_cost"]))
    target2.title = winner["title"]
    target2.category = winner.get("category")
    target2.description = winner.get("description")
    target2.estimated_cost = applied_cost
    target2.is_real_place = bool(winner.get("is_real_place"))
    target2.place_id = winner.get("place_id")
    target2.place_provider = winner.get("place_provider")
    target2.place_provider_id = winner.get("place_provider_id")
    target2.data_source = winner.get("data_source")
    target2.planning_note = winner.get("planning_note") or f"Repaired after {disruption_type} disruption."
    target2.opening_hours = winner.get("opening_hours")
    target2.latitude = winner.get("latitude")
    target2.longitude = winner.get("longitude")
    target2.provenance = {
        **(target2.provenance or {}),
        "repair": {
            "disruption_type": disruption_type,
            "replaced_from": old_title,
            "objective_scores": scores,
            "selected_index": selected_index,
            "note": explanation_note or f"Minimal-change repair for {disruption_type} disruption.",
        },
    }

    proposed.recalculate_costs()

    change = {
        "day": day_number,
        "activity_index": activity_index,
        "old_activity": {
            "title": old_title,
            "estimated_cost": str(old_cost),
            "place_provider_id": target.place_provider_id,
        },
        "new_activity": {
            "title": winner["title"],
            "estimated_cost": str(applied_cost),
            "place_provider_id": winner.get("place_provider_id"),
            "data_source": winner.get("data_source"),
        },
        "reason": explanation_note
        or f"Replaced '{old_title}' after a {disruption_type} disruption (minimal-change repair).",
    }

    preserved = [
        a.title
        for d in proposed.days
        for i, a in enumerate(d.activities)
        if not (d.day_number == day_number and i == activity_index)
    ]

    validation = validate_itinerary(
        proposed.days,
        budget,
        proposed.currency,
        travelers=traveler_count,
        accessibility_required=accessibility_required,
    )

    return {
        "feasible": validation.is_valid,
        "proposed_itinerary": proposed,
        "changed_activities": [change],
        "preserved_activities": preserved,
        "estimated_cost_difference": applied_cost - old_cost,
        "objective_score": scores[selected_index] if selected_index is not None else None,
        "validation": validation,
        "explanation": (
            f"Repaired day {day_number} activity '{old_title}' -> "
            f"'{winner['title']}'. Preserved {len(preserved)} activities."
        ),
    }
