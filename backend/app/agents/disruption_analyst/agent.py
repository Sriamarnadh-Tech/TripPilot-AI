"""Disruption Analyst Agent.

Understands a disruption report and the deterministic evidence assessment,
then produces a structured analyst summary. It must distinguish verified
evidence, unverified reports, conflicting evidence, simulated evidence, and
unavailable sources — and it can never override the deterministic decision
engine. Falls back to a deterministic summary when the LLM is unavailable.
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
You are the Disruption Analyst Agent of a travel planning backend.
You receive one disruption report and the deterministic evidence assessment.
Produce an analyst summary that:
- Restates what is claimed to have happened and where (no new facts).
- Classifies the evidence state as one of: verified_evidence,
  unverified_report, conflicting_evidence, simulated_evidence_only,
  sources_unavailable.
- Lists the claims that most need verification, referencing sources by name.
- Identifies stale or expired evidence when the assessment indicates it.
- Never recommends overriding the deterministic decision; your summary
  informs the traveller and the decision engine.
"""


class AnalystSummary(BaseModel):
    """Structured disruption analysis."""

    claim_summary: str = Field(default="", max_length=1000)
    evidence_state: str = Field(default="unverified_report")
    most_needing_verification: list[str] = Field(default_factory=list, max_length=10)
    stale_evidence_notes: list[str] = Field(default_factory=list, max_length=10)
    conflicts_observed: list[str] = Field(default_factory=list, max_length=10)
    traveller_guidance: str = Field(default="", max_length=600)
    confidence: float = Field(default=0.0, ge=0, le=1)


def _evidence_state_from_assessment(assessment: dict[str, Any]) -> str:
    """Map the deterministic assessment status to an analyst evidence state."""
    status = str(assessment.get("status", ""))
    mapping = {
        "strong_evidence": "verified_evidence",
        "uncertain": "unverified_report",
        "conflicting": "conflicting_evidence",
        "expired": "stale_evidence",
        "invalid_timestamp": "sources_unavailable",
        "invalid_validity_window": "sources_unavailable",
        "weak_evidence": "unverified_report",
    }
    return mapping.get(status, "unverified_report")


def deterministic_summary(
    report: dict[str, Any],
    assessment: dict[str, Any],
    affected_activity: dict[str, Any],
) -> AnalystSummary:
    """Deterministic analyst summary (no LLM required)."""
    conflicts = report.get("conflicting_claims") or []
    provenance = assessment.get("provenance_log") or []
    filtered = [p for p in provenance if p.get("status") == "filtered_shared_provenance"]

    summary = AnalystSummary(
        claim_summary=str(report.get("claim", ""))[:1000],
        evidence_state=_evidence_state_from_assessment(assessment),
        most_needing_verification=(
            [str(c)[:200] for c in conflicts[:5]]
            or [f"Primary source '{report.get('source')}' needs independent confirmation"]
        ),
        stale_evidence_notes=[],
        conflicts_observed=[str(c)[:200] for c in conflicts[:10]],
        traveller_guidance=str(assessment.get("reason", ""))[:600],
        confidence=0.45,
    )
    if filtered:
        summary.stale_evidence_notes.append(
            f"{len(filtered)} corroborating source(s) share provenance with the "
            "primary source and were excluded from the corroboration score."
        )
    if assessment.get("status") == "expired":
        summary.stale_evidence_notes.append("The report's validity window has expired.")
    if affected_activity.get("title"):
        summary.most_needing_verification.append(
            f"Affected activity: {affected_activity['title']} "
            f"(day {report.get('affected_day')})"
        )
    return summary


async def run(
    session: Session,
    workflow: AgentWorkflow,
    *,
    report: dict[str, Any],
    assessment: dict[str, Any],
    affected_activity: dict[str, Any],
) -> AnalystSummary:
    """Analyze the disruption report (LLM with deterministic fallback)."""
    human_prompt = (
        "Disruption report:\n"
        f"{report}\n\n"
        "Deterministic evidence assessment:\n"
        f"{assessment}\n\n"
        "Affected activity:\n"
        f"{affected_activity}\n\n"
        "Produce the structured analyst summary."
    )

    try:
        result = await invoke_structured_agent(
            session,
            workflow,
            agent_name="disruption_analyst",
            node_name="analyze",
            schema=AnalystSummary,
            system_prompt=SYSTEM_PROMPT,
            human_prompt=human_prompt,
            input_data={"source": report.get("source"), "day": report.get("affected_day")},
        )
        return result
    except LLMUnavailableError as exc:
        logger.info("Disruption Analyst Agent using deterministic summary: %s", exc)
        summary = deterministic_summary(report, assessment, affected_activity)
        summary.traveller_guidance += (
            f" [LLM analysis unavailable ({exc}); deterministic summary shown.]"
        )
        return summary
