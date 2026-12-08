"""Verification endpoints: run the nine-stage workflow and list runs."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.dependencies import CurrentUser, SessionDep
from app.schemas.disruption import DisruptionSubmitRequest
from app.services.verification.engine import verify_disruption
from app.services.disruption.service import persist_assessment
from app.services.trip.trip_service import get_owned_trip

router = APIRouter(prefix="/trips", tags=["verification"])


@router.post("/{trip_id}/verification/run")
async def run_verification(
    trip_id: str,
    payload: DisruptionSubmitRequest,
    user: CurrentUser,
    session: SessionDep,
) -> dict:
    """Execute the nine-stage verification workflow for a claim.

    Adapters query actual external information where available; simulated
    adapters (if enabled) are flagged and never treated as authoritative.
    """
    trip = get_owned_trip(session, trip_id, user)
    evidence = payload.report.model_dump(mode="json")

    target_activity: dict = {
        "title": f"Day {payload.report.affected_day} activity "
        f"{payload.report.affected_activity_index}",
        "place_provider_id": None,
    }

    result = await verify_disruption(
        session,
        trip_id=str(trip.id),
        evidence=evidence,
        destination=trip.destination,
        target_activity=target_activity,
    )

    # Persist the post-verification assessment for the evidence history.
    persist_assessment(
        session,
        str(trip.id),
        None,
        result.get("updated_assessment", {}),
        verification_run_id=result.get("verification_run_id"),
    )

    return result


@router.get("/{trip_id}/verification/runs")
def list_verification_runs(trip_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """List verification runs for a trip with per-source outcomes."""
    from sqlalchemy import select

    from app.models.verification import VerificationRun, VerificationSource

    trip = get_owned_trip(session, trip_id, user)
    runs = session.scalars(
        select(VerificationRun)
        .where(VerificationRun.trip_id == trip.id)
        .order_by(VerificationRun.started_at.desc())
    )
    out = []
    for run in runs:
        sources = session.scalars(
            select(VerificationSource).where(VerificationSource.verification_run_id == run.id)
        )
        out.append({
            "id": str(run.id),
            "status": run.status,
            "resolved": run.resolved,
            "final_decision": run.final_decision,
            "attempted_providers": run.attempted_providers,
            "successful_providers": run.successful_providers,
            "unavailable_providers": run.unavailable_providers,
            "audit_log": run.audit_log,
            "started_at": run.started_at.isoformat(),
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "sources": [
                {
                    "adapter_name": s.adapter_name,
                    "adapter_type": s.adapter_type,
                    "is_simulated": s.is_simulated,
                    "status": s.status,
                    "retrieved": s.retrieved_evidence,
                    "error": s.error,
                }
                for s in sources
            ],
        })
    return {"runs": out}
