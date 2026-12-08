"""Revision endpoints: history, comparison, evidence/decision history."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.dependencies import CurrentUser, SessionDep
from app.core.exceptions import NotFoundError
from app.services.disruption.service import get_decision_history
from app.services.revision.revision_service import get_revision_history
from app.services.trip.trip_service import get_owned_trip

router = APIRouter(prefix="/trips", tags=["revisions"])


@router.get("/{trip_id}/revisions")
def list_revisions(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Return the revision ledger (original itinerary preserved separately)."""
    trip = get_owned_trip(session, trip_id, user)
    return {"revisions": get_revision_history(session, trip)}


@router.get("/{trip_id}/revisions/{revision_number}/compare")
def compare_revision(
    trip_id: str,
    revision_number: int,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Compare a historical revision with the current itinerary."""
    from app.services.revision.revision_service import get_current_itinerary, itinerary_to_dict
    from app.models.itinerary import Itinerary

    trip = get_owned_trip(session, trip_id, user)
    historical = session.query(Itinerary).filter(
        Itinerary.trip_id == trip.id,
        Itinerary.revision_number == revision_number,
    ).first()
    if historical is None:
        raise NotFoundError(f"Revision {revision_number} not found for this trip.")
    current = get_current_itinerary(session, trip)

    historical_dict = itinerary_to_dict(historical)
    current_dict = itinerary_to_dict(current) if current else None

    def _titles(snap: dict | None) -> list[str]:
        if not snap:
            return []
        return [
            a["title"]
            for day in snap.get("days", [])
            for a in day.get("activities", [])
        ]

    old_titles = _titles(historical_dict)
    new_titles = _titles(current_dict)
    removed = [t for t in old_titles if t not in new_titles]
    added = [t for t in new_titles if t not in old_titles]

    return {
        "historical_revision": historical_dict,
        "current_revision": current_dict,
        "diff": {"removed": removed, "added": added, "unchanged_count": len(set(old_titles) & set(new_titles))},
    }


@router.get("/{trip_id}/evidence-history")
def evidence_history(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Complete evidence assessment history for a trip."""
    from sqlalchemy import select

    from app.models.evidence import EvidenceAssessment

    trip = get_owned_trip(session, trip_id, user)
    rows = session.scalars(
        select(EvidenceAssessment)
        .where(EvidenceAssessment.trip_id == trip.id)
        .order_by(EvidenceAssessment.assessed_at)
    )
    return {
        "assessments": [
            {
                "id": str(a.id),
                "evidence_score": a.evidence_score,
                "status": a.status,
                "decision": a.decision,
                "reason_codes": a.reason_codes,
                "components": a.components,
                "conflicts": a.conflicts,
                "provenance_log": a.provenance_log,
                "policy_version": a.policy_version,
                "assessed_at": a.assessed_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.get("/{trip_id}/decision-history")
def decision_history(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Complete decision history for a trip."""
    trip = get_owned_trip(session, trip_id, user)
    records = get_decision_history(session, trip.id)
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
