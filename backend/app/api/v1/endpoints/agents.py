"""Agent endpoints: trip understanding, planning workflows, LLM status."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter
from sqlalchemy import select

from app.agents import orchestrator
from app.agents.trip_understanding import agent as understanding_agent
from app.core.dependencies import CurrentUser, SessionDep
from app.core.uuid_utils import parse_uuid
from app.integrations.llm.provider import check_llm_availability
from app.models.agent_execution import AgentWorkflow, WorkflowStatus, WorkflowType
from app.models.itinerary import ItinerarySource
from app.models.itinerary_revision import RevisionAction
from app.schemas.agent import (
    AgentWorkflowOut,
    LLMStatusResponse,
    PlanningWorkflowRequest,
    TripUnderstandingOut,
    TripUnderstandingRequest,
    WorkflowStartResponse,
)
from app.schemas.itinerary import ItineraryProposal
from app.schemas.trip import TripCreate, TripPreferenceIn
from app.services.revision.revision_service import commit_new_revision
from app.services.trip import trip_service
from app.services.validation.engine import validate_itinerary

router = APIRouter(prefix="/agents", tags=["agents"])

VALID_INTERESTS = {"nature", "adventure", "history", "food", "shopping", "relaxation"}


@router.post("/trip-understanding", response_model=TripUnderstandingOut)
async def understand_trip(
    payload: TripUnderstandingRequest,
    user: CurrentUser,
    session: SessionDep,
) -> TripUnderstandingOut:
    """Parse a natural-language trip request into a structured specification.

    Missing essential information is listed explicitly; the agent never
    invents preferences. Falls back to a deterministic parser (marked as such)
    when no LLM is configured.
    """
    workflow = orchestrator._new_workflow(
        session,
        user_id=str(user.id),
        workflow_type=WorkflowType.INITIAL_PLANNING,
    )
    try:
        spec = await understanding_agent.run(
            session,
            workflow,
            request_text=payload.request_text,
            known={
                "known_destination": payload.known_destination,
                "known_start_date": payload.known_start_date,
                "known_end_date": payload.known_end_date,
                "known_budget": payload.known_budget,
                "known_currency": payload.known_currency,
            },
        )
        orchestrator._finish(
            session, workflow, status=WorkflowStatus.COMPLETED,
            result={"spec": spec.model_dump(mode="json")},
        )
        return spec
    except Exception:
        orchestrator._finish(
            session, workflow, status=WorkflowStatus.FAILED,
            error="Trip understanding failed.",
        )
        raise


@router.post("/workflows/initial-planning", response_model=WorkflowStartResponse)
async def run_initial_planning(
    payload: PlanningWorkflowRequest,
    user: CurrentUser,
    session: SessionDep,
) -> WorkflowStartResponse:
    """Run the full agentic initial planning workflow and persist the result.

    When the specification is complete and validation passes, a trip and its
    initial revision are committed. Missing essential fields are returned for
    the caller to collect — never invented.
    """
    outcome = await orchestrator.run_initial_planning(
        session,
        user_id=str(user.id),
        request_text=payload.request_text,
        known_fields=payload.structured.model_dump(mode="json") if payload.structured else None,
    )
    result = outcome.get("result") or {}
    trip_id = None
    message = "Planning completed. See the workflow result for details."

    if result.get("status") == "proposal_valid":
        spec = result.get("spec") or {}
        proposal = ItineraryProposal.model_validate(result["itinerary"])
        trip = trip_service.create_trip(session, user, _trip_create_from_spec(spec))
        report = validate_itinerary(
            proposal.days,
            trip.budget,
            trip.currency,
            travelers=trip.travelers,
            trip_start=trip.start_date,
            trip_end=trip.end_date,
        )
        if report.is_valid:
            commit_new_revision(
                session,
                trip,
                proposal,
                action=RevisionAction.INITIAL_PLAN,
                reason="Initial agent-driven itinerary.",
                source=ItinerarySource.AGENT_INITIAL,
                validation=report.model_dump(mode="json"),
            )
            trip_id = str(trip.id)
            message = "Planning completed; trip created with the agent itinerary."
        else:
            result["status"] = "validation_failed"
            result["validation_errors"] = [e.message for e in report.errors]
            message = "Planning completed but the itinerary failed validation."
    elif result.get("status") == "missing_information":
        message = (
            "Essential information is missing; collect it from the traveller: "
            f"{result.get('missing_fields')}."
        )

    workflow_row = session.get(AgentWorkflow, parse_uuid(outcome["workflow_id"]))
    return WorkflowStartResponse(
        workflow=AgentWorkflowOut(
            id=outcome["workflow_id"],
            trip_id=trip_id,
            workflow_type="initial_planning",
            status=workflow_row.status if workflow_row else WorkflowStatus.COMPLETED.value,
            thread_id=outcome["thread_id"],
            result=result,
            llm_used=outcome.get("llm_used", False),
            started_at=workflow_row.started_at if workflow_row else datetime.now(timezone.utc),
            finished_at=workflow_row.finished_at if workflow_row else None,
        ),
        message=message,
    )


def _trip_create_from_spec(spec: dict) -> TripCreate:
    """Build a TripCreate from an agent-extracted specification."""
    return TripCreate(
        destination=str(spec["destination"]),
        start_date=date.fromisoformat(spec["start_date"]),
        end_date=date.fromisoformat(spec["end_date"]),
        budget=float(spec["budget"]),
        currency=(spec.get("currency") or "INR"),
        travelers=int(spec.get("travelers") or 1),
        preferences=TripPreferenceIn(
            interests=[i for i in spec.get("interests", []) if i in VALID_INTERESTS],
            travel_style=spec.get("travel_style") or "balanced",
        ),
    )


@router.get("/workflows")
def list_workflows(user: CurrentUser, session: SessionDep, limit: int = 20) -> dict:
    """List the authenticated user's agent workflows."""
    rows = session.scalars(
        select(AgentWorkflow)
        .where(AgentWorkflow.user_id == user.id)
        .order_by(AgentWorkflow.started_at.desc())
        .limit(limit)
    )
    return {"workflows": [orchestrator.workflow_to_dict(w) for w in rows]}


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Retrieve a workflow's status, result, and state (ownership enforced)."""
    workflow = orchestrator.get_workflow(session, str(user.id), workflow_id)
    return orchestrator.workflow_to_dict(workflow)


@router.get("/workflows/{workflow_id}/executions")
def get_workflow_executions(workflow_id: str, user: CurrentUser, session: SessionDep) -> dict:
    """Agent execution trace for a workflow (tool usage, latency, status)."""
    workflow = orchestrator.get_workflow(session, str(user.id), workflow_id)
    return {"executions": orchestrator.get_workflow_executions(session, workflow)}


@router.get("/llm/status", response_model=LLMStatusResponse)
async def llm_status(user: CurrentUser) -> LLMStatusResponse:
    """Report LLM configuration and availability explicitly."""
    status = await check_llm_availability()
    return LLMStatusResponse(**status)
