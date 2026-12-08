"""Repair proposal lifecycle: preview creation, acceptance, rejection.

Acceptance flow (all within one database transaction):
1. The proposal must still be PENDING.
2. Optimistic concurrency: the caller's expected base revision must match the
   trip's current revision number.
3. The proposed itinerary is revalidated by the deterministic engine.
4. A new revision is committed via the revision service (trip bump + snapshot
   + ledger entry atomically).
5. The proposal is marked ACCEPTED with a pointer to the committed snapshot.

Rejection marks the proposal REJECTED and never touches the accepted itinerary.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, InfeasibleRepairError, NotFoundError, StaleRevisionError
from app.core.uuid_utils import parse_uuid
from app.models.itinerary import ItinerarySource
from app.models.itinerary_revision import RevisionAction
from app.models.repair_proposal import ChangeType, ProposalStatus, RepairChange, RepairProposal
from app.models.trip import Trip
from app.schemas.itinerary import ItineraryProposal
from app.services.revision.revision_service import commit_new_revision, get_current_itinerary

logger = logging.getLogger(__name__)


def create_proposal(
    session: Session,
    trip: Trip,
    *,
    proposed: ItineraryProposal,
    changed_activities: list[dict[str, Any]],
    preserved_activities: list[str],
    estimated_cost_difference: Decimal,
    objective_score: Optional[float],
    validation: Optional[dict[str, Any]],
    explanation: str,
    base_revision_number: int,
    proposed_revision_number: int,
    disruption_report_id: Optional[str] = None,
    decision_record_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
) -> RepairProposal:
    """Persist a repair proposal awaiting traveller approval."""
    proposal = RepairProposal(
        trip_id=trip.id,
        disruption_report_id=parse_uuid(disruption_report_id),
        decision_record_id=parse_uuid(decision_record_id),
        workflow_id=parse_uuid(workflow_id),
        status=ProposalStatus.PENDING.value,
        base_revision_number=base_revision_number,
        proposed_revision_number=proposed_revision_number,
        changes=changed_activities,
        preserved_activity_count=len(preserved_activities),
        changed_activity_count=len(changed_activities),
        estimated_cost_difference=estimated_cost_difference,
        objective_score=objective_score,
        validation=validation,
        explanation=explanation,
        proposed_snapshot=proposed.model_dump(mode="json"),
    )
    session.add(proposal)
    session.flush()

    for change in changed_activities:
        session.add(RepairChange(
            repair_proposal_id=proposal.id,
            day_number=int(change.get("day", 1)),
            activity_index=int(change.get("activity_index", change.get("index", 0))),
            change_type=ChangeType.REPLACE.value,
            old_activity=change.get("old_activity"),
            new_activity=change.get("new_activity"),
            reason=str(change.get("reason", "Minimal-change repair."))[:500],
        ))
    session.flush()

    logger.info("Created repair proposal %s for trip %s.", proposal.id, trip.id)
    return proposal


def get_proposal(session: Session, trip: Trip, proposal_id: str) -> RepairProposal:
    """Fetch a proposal enforcing trip ownership; 404 otherwise."""
    proposal = session.get(RepairProposal, parse_uuid(proposal_id))
    if proposal is None or proposal.trip_id != trip.id:
        raise NotFoundError("Repair proposal not found.")
    return proposal


def list_proposals(session: Session, trip: Trip, *, pending_only: bool = False) -> list[RepairProposal]:
    """List a trip's repair proposals (optionally pending only)."""
    stmt = (
        select(RepairProposal)
        .where(RepairProposal.trip_id == trip.id)
        .order_by(RepairProposal.created_at.desc())
    )
    if pending_only:
        stmt = stmt.where(RepairProposal.status == ProposalStatus.PENDING.value)
    return list(session.scalars(stmt))


def accept_proposal(
    session: Session,
    trip: Trip,
    proposal: RepairProposal,
    *,
    expected_base_revision: int,
) -> tuple[RepairProposal, int]:
    """Accept a proposal and commit the revision transactionally.

    Raises:
        ConflictError: the proposal was already decided or expired.
        StaleRevisionError: the trip has moved past the proposal's base revision.
        InfeasibleRepairError: the proposal fails deterministic validation.
    """
    if not proposal.is_pending:
        raise ConflictError(
            f"Proposal is already {proposal.status}; only pending proposals can be accepted."
        )

    if expected_base_revision != trip.current_revision_number:
        raise StaleRevisionError(
            f"Proposal was built on revision {proposal.base_revision_number} and expects "
            f"base revision {expected_base_revision}, but the trip is now at revision "
            f"{trip.current_revision_number}."
        )

    # Revalidate the full proposal with the deterministic engine.
    from app.schemas.itinerary import ItineraryProposal
    from app.services.validation.engine import validate_itinerary

    snapshot = proposal.proposed_snapshot
    if not snapshot:
        raise InfeasibleRepairError("Proposal snapshot is missing.")
    proposed = ItineraryProposal.model_validate(snapshot)

    budget = trip.budget
    validation = validate_itinerary(
        proposed.days,
        budget,
        proposed.currency,
        travelers=trip.travelers,
        accessibility_required=bool(trip.preferences and trip.preferences.accessibility_required),
        trip_start=trip.start_date,
        trip_end=trip.end_date,
    )
    if not validation.is_valid:
        raise InfeasibleRepairError(
            "Proposed repair failed validation on re-check.",
            details={"errors": [e.model_dump() for e in validation.errors]},
        )

    # Provenance: when the proposal came from an agent workflow that used the
    # LLM, mark the snapshot source as agent-produced.
    source = ItinerarySource.DETERMINISTIC_REPAIR
    if proposal.workflow_id:
        from app.models.agent_execution import AgentWorkflow

        workflow = session.get(AgentWorkflow, proposal.workflow_id)
        if workflow is not None and workflow.llm_used:
            source = ItinerarySource.AGENT_REPAIR

    itinerary, revision_entry = commit_new_revision(
        session,
        trip,
        proposed,
        action=RevisionAction.REPAIR_ACCEPTED,
        reason="Traveller accepted proposed minimal-change repair.",
        source=source,
        decision_record_id=proposal.decision_record_id,
        changes={"changes": proposal.changes},
        validation=validation.model_dump(mode="json"),
        expected_base_revision=expected_base_revision,
    )

    proposal.status = ProposalStatus.ACCEPTED.value
    proposal.decided_at = revision_entry.committed_at
    proposal.accepted_itinerary_id = itinerary.id
    session.flush()

    logger.info(
        "Accepted repair proposal %s; trip %s committed revision %s.",
        proposal.id, trip.id, revision_entry.revision_number,
    )
    return proposal, revision_entry.revision_number


def reject_proposal(
    session: Session,
    trip: Trip,
    proposal: RepairProposal,
    *,
    reason: str,
) -> RepairProposal:
    """Reject a proposal; the accepted itinerary remains untouched."""
    if not proposal.is_pending:
        raise ConflictError(
            f"Proposal is already {proposal.status}; only pending proposals can be rejected."
        )
    proposal.status = ProposalStatus.REJECTED.value
    proposal.explanation = (proposal.explanation or "")[:400] + f" | Rejected: {reason}"[:200]
    session.flush()

    logger.info("Rejected repair proposal %s for trip %s.", proposal.id, trip.id)
    return proposal


def expire_stale_proposals(session: Session, trip: Trip) -> int:
    """Expire pending proposals built on a revision older than the current one."""
    pending = list_proposals(session, trip, pending_only=True)
    expired = 0
    for proposal in pending:
        if proposal.base_revision_number < trip.current_revision_number:
            proposal.status = ProposalStatus.EXPIRED.value
            expired += 1
    if expired:
        session.flush()
    return expired


def proposal_to_dict(proposal: RepairProposal) -> dict[str, Any]:
    """Serialize a proposal to the API shape."""
    return {
        "id": str(proposal.id),
        "trip_id": str(proposal.trip_id),
        "status": proposal.status,
        "base_revision_number": proposal.base_revision_number,
        "proposed_revision_number": proposal.proposed_revision_number,
        "changes": proposal.changes,
        "preserved_activity_count": proposal.preserved_activity_count,
        "changed_activity_count": proposal.changed_activity_count,
        "estimated_cost_difference": str(proposal.estimated_cost_difference),
        "objective_score": proposal.objective_score,
        "validation": proposal.validation,
        "explanation": proposal.explanation,
        "proposed_snapshot": proposal.proposed_snapshot,
        "created_at": proposal.created_at.isoformat(),
        "decided_at": proposal.decided_at.isoformat() if proposal.decided_at else None,
    }
