"""Trip Understanding Agent.

Understands natural-language trip requests and produces a structured trip
specification. Missing information is reported explicitly — the agent never
invents preferences. Falls back to a deterministic parser when the LLM is
unavailable (clearly marked as ``deterministic_fallback``).
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import invoke_structured_agent
from app.core.exceptions import LLMUnavailableError
from app.models.agent_execution import AgentWorkflow
from app.schemas.agent import TripUnderstandingOut

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the Trip Understanding Agent of a travel planning backend.
Extract a structured trip specification from the user's natural-language request.
Rules:
- Only extract information the user actually provided or that is given in the known fields.
- Never invent destinations, dates, budgets, currencies, or interests.
- When information is missing, list the missing field names in missing_information.
- Dates must be ISO-8601 (YYYY-MM-DD). Interpret relative dates only if a reference
  date is provided in the request text; otherwise mark dates as missing.
- Budget is a number; currency is a 3-letter ISO code.
- interests may contain only: nature, adventure, history, food, shopping, relaxation.
- travel_style may be only: budget_friendly, balanced, comfort.
- confidence reflects how certain you are about the extraction (0-1).
"""

INTEREST_TOKENS = {
    "nature": "nature", "adventure": "adventure", "history": "history",
    "historical": "history", "food": "food", "foodie": "food", "cuisine": "food",
    "shopping": "shopping", "relaxation": "relaxation", "relaxing": "relaxation",
}
STYLE_TOKENS = {
    "budget-friendly": "budget_friendly", "budget friendly": "budget_friendly",
    "cheap": "budget_friendly", "balanced": "balanced", "comfort": "comfort",
    "luxury": "comfort", "comfortable": "comfort",
}


class _AgentTripSpec(BaseModel):
    """Structured extraction contract for the LLM."""

    destination: Optional[str] = Field(default=None, max_length=150)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    budget: Optional[float] = None
    currency: Optional[str] = None
    travelers: Optional[int] = None
    interests: list[str] = Field(default_factory=list)
    travel_style: Optional[str] = None
    accessibility_requirements: Optional[str] = None
    constraints: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0, le=1)
    notes: list[str] = Field(default_factory=list)


def _iso_or_none(value: Optional[str]) -> Optional[str]:
    """Normalize an ISO date string, or None when unparseable."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        return None


async def run(
    session: Session,
    workflow: AgentWorkflow,
    *,
    request_text: str,
    known: Optional[dict[str, Any]] = None,
) -> TripUnderstandingOut:
    """Extract the trip specification (LLM with deterministic fallback)."""
    known = known or {}
    known_lines = "\n".join(
        f"{key.replace('known_', '')}: {value}"
        for key, value in known.items()
        if value not in (None, "")
    )
    human_prompt = (
        f"Request:\n{request_text}\n\n"
        + (f"Caller-provided known fields:\n{known_lines}\n" if known_lines else "")
        + "\nReturn the structured trip specification."
    )

    try:
        result = await invoke_structured_agent(
            session,
            workflow,
            agent_name="trip_understanding",
            node_name="understand",
            schema=_AgentTripSpec,
            system_prompt=SYSTEM_PROMPT,
            human_prompt=human_prompt,
            input_data={"request_text": request_text[:1000], "known": known},
        )
        spec = TripUnderstandingOut(
            destination=result.destination,
            start_date=_iso_or_none(result.start_date),
            end_date=_iso_or_none(result.end_date),
            budget=result.budget,
            currency=(result.currency.upper()[:3] if result.currency else None),
            travelers=result.travelers,
            interests=[i.strip().casefold() for i in result.interests if i.strip()],
            travel_style=result.travel_style,
            accessibility_requirements=result.accessibility_requirements,
            constraints=result.constraints,
            missing_information=result.missing_information,
            confidence=result.confidence,
            notes=result.notes,
        )
        spec.missing_information = compute_missing_fields(spec)
        return spec
    except LLMUnavailableError as exc:
        logger.info("Trip Understanding Agent falling back to deterministic parser: %s", exc)
        fallback = deterministic_parse(request_text, known)
        fallback.notes.append(
            f"LLM unavailable ({exc}); deterministic keyword parser used. "
            "Extraction quality is limited and missing fields must be collected."
        )
        return fallback


def compute_missing_fields(spec: TripUnderstandingOut) -> list[str]:
    """List essential fields still missing from a specification."""
    missing: list[str] = []
    if not spec.destination:
        missing.append("destination")
    if not spec.start_date:
        missing.append("start_date")
    if not spec.end_date:
        missing.append("end_date")
    if spec.budget is None:
        missing.append("budget")
    return missing


def deterministic_parse(
    request_text: str,
    known: Optional[dict[str, Any]] = None,
) -> TripUnderstandingOut:
    """Keyword/date-regex parser used when the LLM is unavailable.

    Deliberately conservative: it extracts only confidently patterned values
    and marks everything else missing.
    """
    known = known or {}
    text = request_text.strip()
    notes: list[str] = []

    destination = known.get("known_destination")
    if not destination:
        match = re.search(
            r"\b(?:trip|visit|travel(?:ing)?|going|planning(?: a)? (?:trip|visit))\s+(?:to|in|for)\s+"
            r"([A-Z][A-Za-z .'\-]{1,60}?)(?:\s+(?:from|on|between|for|in|starting|during)\b|[.,;!\n]|$)",
            text,
            re.IGNORECASE,
        )
        if match:
            destination = match.group(1).strip()

    start_date = _iso_or_none(known.get("known_start_date"))
    end_date = _iso_or_none(known.get("known_end_date"))
    if not start_date:
        dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", text)
        if dates:
            start_date = dates[0]
            if len(dates) > 1 and not end_date:
                end_date = dates[1]

    budget = known.get("known_budget")
    if budget is None:
        budget_match = re.search(r"(?:budget|spend(?:ing)?)[^0-9]{0,20}(\d[\d,]*(?:\.\d+)?)", text, re.IGNORECASE)
        if budget_match:
            budget = float(budget_match.group(1).replace(",", ""))

    currency = known.get("known_currency")
    if not currency:
        currency_match = re.search(r"\b(?:USD|EUR|INR|GBP|JPY|AUD|CAD)\b", text)
        if currency_match:
            currency = currency_match.group(0)

    interests: list[str] = []
    lowered = text.casefold()
    for token, canonical in INTEREST_TOKENS.items():
        if token in lowered and canonical not in interests:
            interests.append(canonical)

    travel_style: Optional[str] = None
    for token, canonical in STYLE_TOKENS.items():
        if token in lowered:
            travel_style = canonical
            break

    travelers: Optional[int] = None
    travelers_match = re.search(r"(\d+)\s*(?:people|persons|travelers|travellers|adults|pax)", lowered)
    if travelers_match:
        travelers = int(travelers_match.group(1))

    spec = TripUnderstandingOut(
        destination=destination,
        start_date=start_date,
        end_date=end_date,
        budget=budget,
        currency=currency,
        travelers=travelers,
        interests=interests,
        travel_style=travel_style,
        accessibility_requirements=None,
        constraints=[],
        missing_information=[],
        confidence=0.4 if destination else 0.2,
        notes=notes,
    )
    spec.missing_information = compute_missing_fields(spec)
    return spec
