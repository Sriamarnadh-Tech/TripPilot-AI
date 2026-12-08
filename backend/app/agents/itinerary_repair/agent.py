"""Itinerary Repair Agent.

Chooses the replacement activity from deterministic Stage-A repair candidates.
The agent considers traveller interests, proximity, budget, accessibility, and
opening hours, then explains its choice. It never writes the accepted itinerary
directly — output feeds the deterministic repair engine, which applies the
change, validates the proposal, and stores it as a preview awaiting approval.
Falls back to the deterministic objective-J selection when the LLM is down.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import invoke_structured_agent
from app.core.exceptions import LLMUnavailableError
from app.models.agent_execution import AgentWorkflow

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the Itinerary Repair Agent of a travel planning backend.
You receive the affected activity, the disruption report, and ranked
replacement candidates (each with provenance). Select ONE replacement:
- Preserve traveller interests and travel style.
- Prefer geographically close candidates; penalize long displacements.
- Respect the remaining budget (prefer candidates within it).
- Consider accessibility requirements when flagged.
- Verify the candidate's opening hours cover the affected time slot when given.
- Choose the candidate that minimizes unnecessary change; if NO candidate is
  acceptable, set acceptable=false and explain why.
- Explain every modification in one or two sentences.
"""


class RepairSelection(BaseModel):
    """Structured replacement selection."""

    acceptable: bool = True
    selected_candidate_index: Optional[int] = Field(default=None, ge=0)
    selection_rationale: str = ""
    trade_offs: list[str] = Field(default_factory=list, max_length=10)
    confidence: float = Field(default=0.0, ge=0, le=1)


def _candidates_brief(candidates: list[dict[str, Any]]) -> str:
    """Render candidates for the LLM prompt."""
    lines: list[str] = []
    for index, candidate in enumerate(candidates):
        lines.append(
            f"[{index}] id={candidate.get('provider_place_id') or 'template'}; "
            f"name={candidate.get('title')}; category={candidate.get('category')}; "
            f"cost={candidate.get('estimated_cost')}; "
            f"distance_km={candidate.get('distance_km')}; "
            f"opening_hours={candidate.get('opening_hours')}; "
            f"source={candidate.get('data_source')}; "
            f"is_real_place={candidate.get('is_real_place')}"
        )
    return "\n".join(lines)


async def run(
    session: Session,
    workflow: AgentWorkflow,
    *,
    affected_activity: dict[str, Any],
    report: dict[str, Any],
    candidates: list[dict[str, Any]],
    remaining_budget: float | None,
    accessibility_required: bool,
    interests: list[str],
) -> RepairSelection:
    """Select a replacement candidate (LLM with deterministic fallback)."""
    human_prompt = (
        "Affected activity:\n"
        f"{affected_activity}\n\n"
        "Disruption report (type, claim, evidence):\n"
        f"{ {k: report.get(k) for k in ('disruption_type', 'claim', 'affected_day')} }\n\n"
        f"Traveller interests: {interests}\n"
        f"Remaining budget: {remaining_budget}\n"
        f"Accessibility required: {accessibility_required}\n\n"
        "Replacement candidates:\n"
        f"{_candidates_brief(candidates)}\n\n"
        "Select the best replacement."
    )

    try:
        result = await invoke_structured_agent(
            session,
            workflow,
            agent_name="itinerary_repair",
            node_name="select_replacement",
            schema=RepairSelection,
            system_prompt=SYSTEM_PROMPT,
            human_prompt=human_prompt,
            input_data={"candidate_count": len(candidates)},
        )
        # Guard the LLM's index against out-of-range or None when acceptable.
        if result.acceptable and (
            result.selected_candidate_index is None
            or result.selected_candidate_index >= len(candidates)
        ):
            raise ValueError("Selected candidate index is out of range.")
        return result
    except LLMUnavailableError as exc:
        logger.info("Itinerary Repair Agent using deterministic selection: %s", exc)
        best = deterministic_select(candidates, remaining_budget)
        return RepairSelection(
            acceptable=candidates != [],
            selected_candidate_index=best,
            selection_rationale=(
                f"Deterministic objective-J selection (LLM unavailable: {exc}). "
                "The candidate minimizes cost change, preference distance, and budget penalty."
            ),
            trade_offs=["Selection made without LLM judgment."],
            confidence=0.5,
        )
    except ValueError as exc:
        # Structured but invalid selection: fall back to deterministic choice.
        logger.warning("Repair agent produced invalid selection (%s); deterministic fallback.", exc)
        best = deterministic_select(candidates, remaining_budget)
        return RepairSelection(
            acceptable=candidates != [],
            selected_candidate_index=best,
            selection_rationale=(
                f"Agent selection was invalid ({exc}); deterministic fallback used."
            ),
            confidence=0.4,
        )


def deterministic_select(
    candidates: list[dict[str, Any]],
    remaining_budget: float | None,
) -> int | None:
    """Rank candidates by the heuristic used pre-LLM (first is best)."""
    if not candidates:
        return None

    def score(candidate: dict[str, Any]) -> float:
        cost = float(candidate.get("estimated_cost") or 0.0)
        distance = float(candidate.get("distance_km") or 0.0)
        real = 0.0 if candidate.get("is_real_place") else 0.3
        budget_penalty = 0.0
        if remaining_budget is not None and cost > remaining_budget:
            budget_penalty = (cost - remaining_budget) / max(remaining_budget, 1.0)
        return real + distance / 10.0 + budget_penalty

    return min(range(len(candidates)), key=lambda i: score(candidates[i]))
