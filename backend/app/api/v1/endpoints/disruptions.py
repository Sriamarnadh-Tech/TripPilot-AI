"""Disruption endpoints: submit reports, process workflows, view decisions."""

from __future__ import annotations

import logging

from fastapi import APIRouter

from app.agents import orchestrator
from app.core.dependencies import CurrentUser, SessionDep
from app.schemas.disruption import (
    DisruptionProcessResponse,
    DisruptionReportOut,
    DisruptionSubmitRequest,
)
from app.services.decision.hybrid_policy import decide_hybrid_action
from app.services.discovery.place_store import attach_place_ids, upsert_discovered_places
from app.services.discovery.service import discover_places_with_curated_fallback
from app.services.disruption import service as disruption_service
from app.services.trip.trip_service import get_owned_trip

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trips", tags=["disruptions"])


@router.post("/{trip_id}/disruptions", response_model=DisruptionProcessResponse)
async def submit_disruption(
    trip_id: str,
    payload: DisruptionSubmitRequest,
    user: CurrentUser,
    session: SessionDep,
) -> DisruptionProcessResponse:
    """Ingest a disruption report, run the full orchestration workflow, and
    persist evidence, assessments, and the decision record.

    When the decision warrants repair, a minimal-change repair proposal is
    created in PENDING status awaiting traveller approval — the accepted
    itinerary is never modified automatically.
    """
    trip = get_owned_trip(session, trip_id, user)

    report = disruption_service.persist_report(session, trip, payload.report)

    # Assemble the replacement candidate pool from discovery (curated fallback
    # clearly labeled). Candidates feed repair Stage A.
    discovery = await discover_places_with_curated_fallback(
        trip.destination, category="both", limit=30
    )
    candidate_pool: list[dict] = []
    if discovery.get("success"):
        discovered = discovery.get("places", [])
        if discovered:
            mapping = upsert_discovered_places(session, discovered)
            attach_place_ids(discovered, mapping)
        candidate_pool = discovered

    outcome = await orchestrator.run_disruption_workflow(
        session,
        user_id=str(user.id),
        trip=trip,
        report=report,
        candidate_pool=candidate_pool,
    )

    return DisruptionProcessResponse(
        success=outcome.get("workflow_status") != "failed",
        status=(outcome.get("result") or {}).get("status", "unknown"),
        decision=((outcome.get("result") or {}).get("decision") or {}).get("final_action", "unknown"),
        decision_result=(outcome.get("result") or {}).get("decision"),
        proposed_revision=(outcome.get("result") or {}).get("proposed_revision"),
        current_revision=(outcome.get("result") or {}).get("current_revision"),
        repair_proposal_id=(outcome.get("result") or {}).get("repair_proposal_id"),
        changes=((outcome.get("result") or {}).get("repair_result") or {}).get("changes", []),
        trace=outcome.get("trace", []),
        explanation=(outcome.get("result") or {}).get("explanation"),
        workflow_id=outcome.get("workflow_id"),
        llm_used=bool(outcome.get("llm_used")),
    )


@router.get("/{trip_id}/disruptions", response_model=list[DisruptionReportOut])
def list_disruptions(trip_id: str, user: CurrentUser, session: SessionDep) -> list[DisruptionReportOut]:
    """List persisted disruption reports for a trip."""
    trip = get_owned_trip(session, trip_id, user)
    reports = disruption_service.list_reports(session, trip.id)
    return [DisruptionReportOut.model_validate(r) for r in reports]


@router.get("/{trip_id}/decisions")
def list_decisions(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Decision history for a trip with explanations and evidence references."""
    trip = get_owned_trip(session, trip_id, user)
    records = disruption_service.get_decision_history(session, trip.id)
    return {
        "decisions": [
            {
                "id": str(d.id),
                "final_action": d.final_action,
                "rule_decision": d.rule_decision,
                "ml_recommendation": d.ml_recommendation,
                "safety_override": d.safety_override,
                "reason_codes": d.reason_codes,
                "explanation": d.explanation,
                "evidence_score": d.evidence_score,
                "policy_version": d.policy_version,
                "model_version": d.model_version,
                "decided_at": d.decided_at.isoformat(),
            }
            for d in records
        ]
    }


@router.post("/{trip_id}/assess")
def assess_evidence_only(
    trip_id: str,
    payload: DisruptionSubmitRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Run a standalone hybrid assessment WITHOUT persisting a report or
    proposing a repair. Useful for what-if analysis."""
    trip = get_owned_trip(session, trip_id, user)
    decision = decide_hybrid_action(
        session, payload.report.model_dump(mode="json"), force_rule_only=False
    )
    return {
        "decision": decision,
        "note": "Standalone assessment; nothing was persisted or modified.",
    }
