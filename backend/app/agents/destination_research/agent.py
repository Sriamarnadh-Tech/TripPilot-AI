"""Destination Research Agent.

Researches the destination through the real discovery tools (geocoding +
OpenStreetMap/Overpass or Geoapify), then analyzes the retrieved records:
categorization rationale, interest ranking, and information gaps. The LLM
never invents venues — it only analyzes records returned by the discovery
tools, each carrying full provenance. When the LLM is unavailable, the
deterministic ranking summary is used and marked as such.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import invoke_structured_agent, trace_append
from app.core.exceptions import LLMUnavailableError
from app.models.agent_execution import AgentWorkflow
from app.services.discovery.service import discover_places
from app.services.planning.interest_matching import matches_interest

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the Destination Research Agent of a travel planning backend.
You receive discovered place records (with provenance) and the traveller's
interests. Your job is to analyze the records, NOT to invent any venue:
- Summarize which attraction categories are well covered and which are sparse.
- Point out records with missing metadata (no opening hours, no address, ...).
- Note where the discovery radius or category filter should be adjusted.
- Reference places strictly by their provider_place_id.
- Never claim unavailable information is verified.
"""

MAX_PLACES_IN_PROMPT = 40


class ResearchSummary(BaseModel):
    """Structured analysis of discovered places."""

    destination_assessment: str = Field(default="", max_length=1200)
    well_covered_categories: list[str] = Field(default_factory=list)
    sparse_categories: list[str] = Field(default_factory=list)
    notable_places: list[str] = Field(default_factory=list, max_length=20)
    metadata_gaps: list[str] = Field(default_factory=list, max_length=20)
    recommended_adjustments: list[str] = Field(default_factory=list, max_length=10)
    confidence: float = Field(default=0.0, ge=0, le=1)


def _places_brief(places: list[dict[str, Any]]) -> str:
    """Render a compact but complete view of discovered places for the LLM."""
    lines: list[str] = []
    for idx, place in enumerate(places[:MAX_PLACES_IN_PROMPT]):
        parts = [
            f"id={place.get('provider_place_id')}",
            f"name={place.get('name')}",
            f"category={place.get('category')}",
            f"subcategory={place.get('subcategory')}",
            f"distance_km={place.get('distance_km')}",
            f"opening_hours={'yes' if place.get('opening_hours') else 'missing'}",
            f"address={'yes' if place.get('address') else 'missing'}",
            f"status={place.get('verification_status')}",
        ]
        lines.append(f"{idx}: " + ", ".join(str(p) for p in parts))
    return "\n".join(lines)


def deterministic_summary(
    places: list[dict[str, Any]],
    interests: list[str],
    discovery_result: dict[str, Any],
) -> ResearchSummary:
    """Rule-based research summary used when the LLM is unavailable."""
    attractions = [p for p in places if p.get("category") == "attraction"]
    restaurants = [p for p in places if p.get("category") == "restaurant"]

    well_covered: list[str] = []
    if len(attractions) >= 3:
        well_covered.append("attractions")
    if len(restaurants) >= 2:
        well_covered.append("restaurants")

    matched_interests = [
        i for i in interests
        if any(matches_interest(p, i) for p in places)
    ]
    sparse = [i for i in interests if i not in matched_interests]

    gaps = [
        f"{p.get('name')}: opening hours missing"
        for p in places[:10]
        if not p.get("opening_hours")
    ]

    notes = list(discovery_result.get("notes", []))
    if not discovery_result.get("provider_available"):
        notes.append("Discovery provider was unavailable; results may be curated fallbacks.")

    notable = [p.get("name") or "" for p in (attractions[:5] + restaurants[:3])]

    return ResearchSummary(
        destination_assessment=(
            f"{len(places)} places discovered around {discovery_result.get('destination')}: "
            f"{len(attractions)} attractions, {len(restaurants)} restaurants/cafes."
        ),
        well_covered_categories=well_covered,
        sparse_categories=sparse,
        notable_places=[n for n in notable if n],
        metadata_gaps=gaps,
        recommended_adjustments=[
            "Consider widening the radius if fewer than 5 attractions were found."
        ] if len(attractions) < 5 else [],
        confidence=0.5,
    )


async def run(
    session: Session,
    workflow: AgentWorkflow,
    state: dict[str, Any],
) -> dict[str, Any]:
    """Execute research: discovery tools + LLM analysis (fallback deterministic)."""
    destination = state["destination"]
    interests: list[str] = state.get("structured_spec", {}).get("interests", []) or []
    radius = state.get("structured_spec", {}).get("discovery_radius_m")
    limit = state.get("structured_spec", {}).get("discovery_limit")

    discovery_result = await discover_places(
        destination, category="both", radius_m=radius, limit=limit or 30
    )
    places = discovery_result.get("places", [])

    summary: ResearchSummary
    mode = "deterministic_fallback"
    try:
        result = await invoke_structured_agent(
            session,
            workflow,
            agent_name="destination_research",
            node_name="research",
            schema=ResearchSummary,
            system_prompt=SYSTEM_PROMPT,
            human_prompt=(
                f"Destination: {destination}\n"
                f"Traveller interests: {interests}\n"
                f"Discovery provider: {discovery_result.get('provider')} "
                f"(available={discovery_result.get('provider_available')})\n"
                f"Provider notes: {discovery_result.get('notes')}\n"
                f"Discovered places:\n{_places_brief(places)}\n\n"
                "Analyze these discovered records."
            ),
            input_data={"destination": destination, "count": len(places)},
        )
        summary = result
        mode = "llm"
    except LLMUnavailableError as exc:
        logger.info("Destination Research Agent using deterministic summary: %s", exc)
        summary = deterministic_summary(places, interests, discovery_result)
        summary.metadata_gaps.append(f"LLM analysis unavailable: {exc}")

    # Rank places by interest (deterministic, done regardless of LLM mode).
    from app.services.discovery.selection import rank_by_interest

    ranked = rank_by_interest(places, interests)

    trace = trace_append(
        state,
        "research",
        f"Discovered {len(places)} places via {discovery_result.get('provider')}; "
        f"research analysis mode: {mode}.",
        details={"well_covered": summary.well_covered_categories, "sparse": summary.sparse_categories},
    )

    return {
        "discovery_result": discovery_result,
        "ranked_places": ranked,
        "research_summary": summary.model_dump(mode="json"),
        "research_mode": mode,
        "trace": trace,
    }
