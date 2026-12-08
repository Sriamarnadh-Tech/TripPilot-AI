"""Repair proposal endpoints: preview, accept, reject."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.dependencies import CurrentUser, SessionDep
from app.schemas.repair import AcceptProposalRequest, RejectProposalRequest
from app.services.repair import proposal_service
from app.services.trip.trip_service import get_owned_trip

router = APIRouter(prefix="/trips", tags=["repairs"])


@router.get("/{trip_id}/repairs")
def list_repairs(
    trip_id: str,
    user: CurrentUser,
    session: SessionDep,
    pending_only: bool = False,
) -> dict:
    """List repair proposals for a trip (proposals never auto-apply)."""
    trip = get_owned_trip(session, trip_id, user)
    proposals = proposal_service.list_proposals(session, trip, pending_only=pending_only)
    return {"proposals": [proposal_service.proposal_to_dict(p) for p in proposals]}


@router.get("/{trip_id}/repairs/{proposal_id}")
def get_repair(trip_id: str, proposal_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Retrieve one repair proposal preview with its full diff and validation."""
    trip = get_owned_trip(session, trip_id, user)
    proposal = proposal_service.get_proposal(session, trip, proposal_id)
    return proposal_service.proposal_to_dict(proposal)


@router.post("/{trip_id}/repairs/{proposal_id}/accept")
def accept_repair(
    trip_id: str,
    proposal_id: str,
    payload: AcceptProposalRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Accept a pending repair proposal and commit a new revision transactionally.

    Optimistic concurrency is enforced via ``expected_base_revision``; stale
    proposals are rejected with 409 and never overwrite newer itineraries.
    """
    trip = get_owned_trip(session, trip_id, user)
    proposal = proposal_service.get_proposal(session, trip, proposal_id)
    proposal, revision = proposal_service.accept_proposal(
        session, trip, proposal, expected_base_revision=payload.expected_base_revision
    )
    return {
        "success": True,
        "proposal_id": str(proposal.id),
        "committed_revision": revision,
        "message": f"Revision {revision} committed atomically.",
    }


@router.post("/{trip_id}/repairs/{proposal_id}/reject")
def reject_repair(
    trip_id: str,
    proposal_id: str,
    payload: RejectProposalRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Reject a pending repair proposal; the accepted itinerary stays intact."""
    trip = get_owned_trip(session, trip_id, user)
    proposal = proposal_service.get_proposal(session, trip, proposal_id)
    proposal_service.reject_proposal(session, trip, proposal, reason=payload.reason)
    return {
        "success": True,
        "proposal_id": str(proposal.id),
        "message": "Proposal rejected. Current itinerary preserved intact.",
    }
