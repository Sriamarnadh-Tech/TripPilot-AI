"""Itinerary Planning Agent.

Selects and sequences discovered places into day slots. The LLM works strictly
on candidate place records handed to it (referenced by provider_place_id) and
must explain every selection; the deterministic generator is used as fallback.
Its proposal passes through the deterministic validation engine — agents cannot
override failed validation.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.agents.base import invoke_structured_agent, trace_append
from app.core.config import get_settings
from app.core.exceptions import LLMUnavailableError
from app.models.agent_execution import AgentWorkflow
from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal
from app.services.planning.generator import generate_itinerary
from app.services.planning.interest_matching import matches_interest

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the Itinerary Planning Agent of a travel planning backend.
You receive candidate places (with ids), trip dates, interests, travel style,
and the daily slot plan. Build a day-by-day itinerary:
- Use ONLY the given candidate places; reference them by provider_place_id.
- Respect the interests; do not invent places or activities outside the list.
- Keep each day geographically coherent: minimize backtracking between slots.
- Where opening hours exist, schedule inside them when possible.
- If no candidate suits a slot, set provider_place_id to null and title to
  "{interest} experience (illustrative)" — it will be flagged as illustrative.
- Provide a one-sentence rationale for each activity.
- Estimated costs are per-person estimates; use null to accept the default.
"""


class _AgentActivity(BaseModel):
    """LLM-proposed single activity."""

    day_number: int = Field(ge=1)
    slot_index: int = Field(ge=0)
    provider_place_id: Optional[str] = None
    title: str
    rationale: str = ""
    estimated_cost_per_person: Optional[float] = None


class _AgentItinerary(BaseModel):
    """LLM-proposed full itinerary."""

    activities: list[_AgentActivity]
    overall_strategy: str = ""

    @model_validator(mode="after")
    def _non_empty(self) -> "_AgentItinerary":
        """Require at least one activity."""
        if not self.activities:
            raise ValueError("The itinerary proposal must contain at least one activity.")
        return self


def _places_brief(places: list[dict[str, Any]]) -> str:
    """Compact candidate listing with slot-scheduling hints."""
    lines: list[str] = []
    for place in places:
        lines.append(
            f"id={place.get('provider_place_id')}; name={place.get('name')}; "
            f"category={place.get('category')}; subcategory={place.get('subcategory')}; "
            f"distance_km={place.get('distance_km')}; "
            f"opening_hours={place.get('opening_hours')}; "
            f"cost_hint={place.get('estimated_cost_hint')}"
        )
    return "\n".join(lines)


async def build_llm_itinerary(
    session: Session,
    workflow: AgentWorkflow,
    state: dict[str, Any],
) -> tuple[ItineraryProposal, str]:
    """Produce an itinerary proposal via the LLM (or deterministic fallback).

    Returns:
        (proposal, mode) where mode is "llm" or "deterministic_fallback".
    """
    settings = get_settings()
    spec = state.get("structured_spec", {})
    destination = state["destination"]
    start_date = date.fromisoformat(spec["start_date"])
    end_date = date.fromisoformat(spec["end_date"])
    travelers = int(spec.get("travelers") or 1)
    interests: list[str] = spec.get("interests") or []
    travel_style = spec.get("travel_style") or "balanced"
    places = state.get("ranked_places", [])

    slot_times = list(settings.planning_slot_times)
    slot_durations = list(settings.planning_slot_durations_minutes)
    days = (end_date - start_date).days + 1
    costs = settings.planning_costs_for_style(travel_style)

    human_prompt = (
        f"Destination: {destination}\n"
        f"Dates: {start_date} to {end_date} ({days} days)\n"
        f"Travelers: {travelers}; Travel style: {travel_style}\n"
        f"Interests: {interests}\n"
        f"Daily slots: times={slot_times}, durations={slot_durations}\n"
        f"Candidate places:\n{_places_brief(places)}\n\n"
        f"Previous validation feedback (fix these issues if present): "
        f"{state.get('validation_feedback') or 'none'}\n\n"
        "Propose the complete itinerary as structured activities covering every "
        f"day and slot ({days} days x {len(slot_times)} slots)."
    )

    try:
        agent_result = await invoke_structured_agent(
            session,
            workflow,
            agent_name="itinerary_planning",
            node_name="plan",
            schema=_AgentItinerary,
            system_prompt=SYSTEM_PROMPT,
            human_prompt=human_prompt,
            attempt=int(state.get("plan_attempts", 1)),
            input_data={"destination": destination, "n_candidates": len(places)},
        )
    except LLMUnavailableError as exc:
        logger.info("Itinerary Planning Agent using deterministic generator: %s", exc)
        proposal = generate_itinerary(
            destination=destination,
            start_date=start_date,
            end_date=end_date,
            travelers=travelers,
            travel_style=travel_style,
            interests=interests,
            places=places,
        )
        proposal.notes.append(
            f"LLM unavailable ({exc}); deterministic generator produced this itinerary."
        )
        return proposal, "deterministic_fallback"

    # Resolve the LLM selection back onto real place records.
    place_index: dict[str, dict[str, Any]] = {}
    for place in places:
        pid = place.get("provider_place_id")
        if pid:
            place_index[str(pid)] = place

    day_rows: dict[int, list[_AgentActivity]] = {}
    for activity in agent_result.activities:
        day_rows.setdefault(activity.day_number, []).append(activity)

    result_days: list[DayPlanProposal] = []
    for day_number in range(1, days + 1):
        day_date = start_date + timedelta(days=day_number - 1)
        row_activities = sorted(day_rows.get(day_number, []), key=lambda a: a.slot_index)
        activities: list[ActivityProposal] = []
        for index in range(len(slot_times)):
            interest = interests[(day_number + index - 1) % len(interests)] if interests else None
            chosen = next((a for a in row_activities if a.slot_index == index), None)
            slot_cost = Decimal(str(costs[index % len(costs)])) * travelers
            if chosen and chosen.estimated_cost_per_person is not None:
                slot_cost = Decimal(str(chosen.estimated_cost_per_person)) * travelers

            place = place_index.get(str(chosen.provider_place_id)) if chosen else None
            if chosen is None:
                chosen = _AgentActivity(
                    day_number=day_number,
                    slot_index=index,
                    title=f"{(interest or 'local').title()} experience (illustrative)",
                    rationale="Auto-filled slot; agent did not propose an activity.",
                )

            if place is not None:
                activities.append(ActivityProposal(
                    day_number=day_number,
                    date=day_date,
                    start_time=slot_times[index],
                    duration_minutes=slot_durations[index],
                    title=place.get("name") or chosen.title,
                    category=place.get("category"),
                    description=place.get("description"),
                    estimated_cost=slot_cost,
                    place_id=place.get("place_id"),
                    place_provider=place.get("provider"),
                    place_provider_id=place.get("provider_place_id"),
                    is_real_place=True,
                    interest_match=interest,
                    data_source=place.get("source_attribution") or place.get("provider"),
                    provenance={
                        "provider": place.get("provider"),
                        "provider_place_id": place.get("provider_place_id"),
                        "verification_status": place.get("verification_status"),
                        "rationale": chosen.rationale,
                        "agent_strategy": agent_result.overall_strategy,
                    },
                    opening_hours=place.get("opening_hours"),
                    latitude=place.get("latitude"),
                    longitude=place.get("longitude"),
                ))
            else:
                activities.append(ActivityProposal(
                    day_number=day_number,
                    date=day_date,
                    start_time=slot_times[index],
                    duration_minutes=slot_durations[index],
                    title=chosen.title,
                    category="illustrative",
                    estimated_cost=slot_cost,
                    is_real_place=False,
                    interest_match=interest,
                    data_source="Trip Pilot AI template",
                    provenance={"kind": "illustrative", "rationale": chosen.rationale},
                    planning_note=(
                        "No discovered place was selected for this slot; "
                        "illustrative activity, not a verified venue."
                    ),
                ))

        result_days.append(DayPlanProposal(
            day_number=day_number,
            date=day_date,
            destination=destination,
            activities=activities,
        ))

    proposal = ItineraryProposal(
        days=result_days,
        currency=spec.get("currency") or "INR",
        notes=[f"Planning strategy: {agent_result.overall_strategy}"],
    )
    proposal.recalculate_costs()
    return proposal, "llm"


def validation_feedback_message(errors: list[str]) -> str:
    """Render validation errors as actionable feedback for the planning agent."""
    return "\n".join(f"- {e}" for e in errors)
