"""Workflow orchestrator: creates, runs, and persists LangGraph workflows.

Responsibilities:
- Create an ``AgentWorkflow`` row per run with a unique thread id.
- Assemble initial state for the planning and disruption graphs.
- Invoke the graph with the configured recursion limit.
- Persist state snapshots, results, status, and error information.
- Repair proposals produced by the disruption graph land in PENDING status
  (human-approval step); acceptance happens through the repairs API.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agents.graph import build_disruption_graph, build_planning_graph
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionError
from app.models.agent_execution import AgentWorkflow, WorkflowStatus, WorkflowType
from app.models.disruption import DisruptionReport
from app.models.trip import Trip
from app.services.revision.revision_service import get_current_itinerary
from app.services.revision.revision_service import itinerary_to_dict
from app.services.revision.revision_service import get_itinerary_as_proposal
from app.integrations.llm import provider as llm_provider

logger = logging.getLogger(__name__)


def _new_workflow(
    session: Session,
    *,
    user_id: str,
    workflow_type: WorkflowType,
    trip_id: Optional[str] = None,
) -> AgentWorkflow:
    """Create and persist a new workflow row."""
    from app.core.uuid_utils import parse_uuid

    workflow = AgentWorkflow(
        trip_id=parse_uuid(trip_id),
        user_id=parse_uuid(user_id),
        workflow_type=workflow_type.value,
        status=WorkflowStatus.RUNNING.value,
        thread_id=uuid4().hex,
        started_at=datetime.now(timezone.utc),
    )
    session.add(workflow)
    session.flush()
    return workflow


def _json_safe(value: Any) -> Any:
    """Convert a workflow payload to a JSON-serializable structure."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _finish(
    session: Session,
    workflow: AgentWorkflow,
    *,
    status: WorkflowStatus,
    result: Optional[dict[str, Any]] = None,
    error: Optional[str] = None,
    state_snapshot: Optional[dict[str, Any]] = None,
) -> AgentWorkflow:
    """Set terminal workflow status and persist the final state (JSON-safe)."""
    workflow.status = status.value
    workflow.result = _json_safe(result)
    workflow.error = error[:4000] if error else None
    workflow.state_snapshot = _json_safe(state_snapshot)
    workflow.finished_at = datetime.now(timezone.utc)
    session.flush()
    return workflow


async def run_initial_planning(
    session: Session,
    *,
    user_id: str,
    request_text: str,
    known_fields: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Execute the initial planning workflow (understand → research → plan → validate).

    Returns:
        The final workflow record plus its result payload. When essential
        information is missing, the result requests it instead of inventing
        values. When validation fails after bounded retries, the errors are
        reported honestly.
    """
    settings = get_settings()
    workflow = _new_workflow(
        session, user_id=user_id, workflow_type=WorkflowType.INITIAL_PLANNING
    )

    initial_state: dict[str, Any] = {
        "request_text": request_text,
        "structured_spec": dict(known_fields or {}),
        "missing_information": [],
        "plan_attempts": 1,
        "max_plan_attempts": settings.agent_max_validation_retries,
        "trace": [],
    }

    graph = build_planning_graph(session, str(workflow.id))
    config = {
        "recursion_limit": settings.agent_max_iterations,
        "configurable": {"thread_id": workflow.thread_id},
    }
    try:
        final_state = await graph.ainvoke(initial_state, config=config)
    except Exception as exc:  # noqa: BLE001 - workflow-level failure recorded
        logger.exception("Planning workflow failed.")
        _finish(session, workflow, status=WorkflowStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}", state_snapshot=initial_state)
        raise AgentExecutionError(f"Planning workflow failed: {exc}") from exc

    missing = final_state.get("outcome_missing_fields")
    if missing:
        _finish(
            session, workflow, status=WorkflowStatus.COMPLETED,
            result={"status": "missing_information", "missing_fields": missing,
                    "spec": final_state.get("structured_spec", {})},
            state_snapshot=final_state,
        )
        return _serialize(workflow, final_state)

    itinerary_payload = final_state.get("itinerary")
    if not itinerary_payload:
        _finish(session, workflow, status=WorkflowStatus.FAILED,
                error="Workflow produced no itinerary.", state_snapshot=final_state)
        raise AgentExecutionError("Planning workflow produced no itinerary.")

    validation_errors = final_state.get("validation_errors") or []
    status = WorkflowStatus.COMPLETED
    result = {
        "status": "proposal_valid" if not validation_errors else "validation_failed",
        "spec": final_state.get("structured_spec", {}),
        "itinerary": itinerary_payload,
        "planning_mode": final_state.get("planning_mode"),
        "research_summary": final_state.get("research_summary"),
        "validation_errors": validation_errors,
        "missing_information": final_state.get("missing_information", []),
    }
    _finish(session, workflow, status=status, result=result, state_snapshot=final_state)
    return _serialize(workflow, final_state)


async def run_disruption_workflow(
    session: Session,
    *,
    user_id: str,
    trip: Trip,
    report: DisruptionReport,
    candidate_pool: Optional[list[dict[str, Any]]] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Execute the disruption workflow for a persisted report.

    The workflow runs the analyst agent, the hybrid decision engine, bounded
    verification, and (when warranted) the repair agent — producing a PENDING
    repair proposal that awaits traveller approval.
    """
    settings = get_settings()
    if now is None:
        now = datetime.now(timezone.utc)

    workflow = _new_workflow(
        session,
        user_id=user_id,
        workflow_type=WorkflowType.DISRUPTION_PROCESSING,
        trip_id=str(trip.id),
    )
    report.workflow_id = workflow.id
    session.flush()

    current_itinerary_row = get_current_itinerary(session, trip)
    itinerary_dict: list[dict[str, Any]] = []
    if current_itinerary_row is not None:
        proposal = get_itinerary_as_proposal(current_itinerary_row)
        itinerary_dict = [day.model_dump(mode="json") for day in proposal.days]
    else:
        # The itinerary is stored in the report's trip; without a snapshot we
        # cannot repair. Fail honestly.
        _finish(session, workflow, status=WorkflowStatus.FAILED,
                error="Trip has no committed itinerary to repair.")
        raise AgentExecutionError("Trip has no committed itinerary; plan a trip first.")

    prefs = trip.preferences
    initial_state: dict[str, Any] = {
        "trip_id": str(trip.id),
        "disruption_report_id": str(report.id),
        "workflow_id": str(workflow.id),
        "report": {
            "disruption_type": report.disruption_type,
            "affected_day": report.affected_day,
            "affected_activity_index": report.affected_activity_index,
            "source": report.source,
            "source_id": report.source_id,
            "provenance_group": report.provenance_group,
            "observed_at": report.observed_at.isoformat(),
            "valid_until": report.valid_until.isoformat() if report.valid_until else None,
            "confidence": report.reported_confidence,
            "source_reliability": report.source_reliability,
            "location_relevance": report.location_relevance,
            "claim": report.claim,
            "corroborating_sources": report.corroborating_sources or [],
            "conflicting_claims": report.conflicting_claims or [],
        },
        "destination": trip.destination,
        "travelers": trip.travelers,
        "budget": float(trip.budget),
        "current_itinerary": itinerary_dict,
        "current_revision": trip.current_revision_number,
        "repair_candidate_pool": candidate_pool or [],
        "structured_spec": {
            "interests": prefs.interests if prefs else [],
            "travel_style": prefs.travel_style if prefs else "balanced",
            "accessibility_required": prefs.accessibility_required if prefs else False,
        },
        "verification_attempts": 0,
        "max_verification_attempts": settings.verification_max_loops,
        "_now": now,
        "trace": [],
    }

    graph = build_disruption_graph(session, str(workflow.id), trip)
    config = {
        "recursion_limit": settings.agent_max_iterations,
        "configurable": {"thread_id": workflow.thread_id},
    }
    try:
        final_state = await graph.ainvoke(initial_state, config=config)
    except Exception as exc:  # noqa: BLE001 - workflow-level failure recorded
        logger.exception("Disruption workflow failed.")
        _finish(session, workflow, status=WorkflowStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}", state_snapshot=initial_state)
        raise AgentExecutionError(f"Disruption workflow failed: {exc}") from exc

    outcome = final_state.get("outcome_status", "unknown")
    status = WorkflowStatus.COMPLETED
    if outcome == "repair_proposed":
        status = WorkflowStatus.AWAITING_APPROVAL
    elif outcome in ("invalid_entity", "repair_failed"):
        status = WorkflowStatus.FAILED

    result = {
        "status": outcome,
        "decision": final_state.get("decision"),
        "assessment": final_state.get("assessment"),
        "analyst_summary": final_state.get("analyst_summary"),
        "explanation": final_state.get("explanation") or final_state.get("error"),
        "repair_proposal_id": final_state.get("repair_proposal_id"),
        "proposed_revision": final_state.get("proposed_revision"),
        "repair_result": final_state.get("repair_result"),
        "verification_result": final_state.get("verification_result"),
        "current_revision": final_state.get("current_revision"),
        "llm_used": workflow.llm_used,
        "trace": final_state.get("trace", []),
    }
    _finish(session, workflow, status=status, result=result, state_snapshot=final_state)

    from app.services.disruption.service import mark_report_status

    mark_report_status(session, report, outcome)

    return _serialize(workflow, final_state)


def _serialize(workflow: AgentWorkflow, final_state: dict[str, Any]) -> dict[str, Any]:
    """Serialize the workflow record and final state for API responses."""
    return {
        "workflow_id": str(workflow.id),
        "workflow_status": workflow.status,
        "thread_id": workflow.thread_id,
        "llm_used": workflow.llm_used,
        "result": workflow.result,
        "error": workflow.error,
        "trace": final_state.get("trace", []),
    }


def get_workflow(session: Session, user_id: str, workflow_id: str) -> AgentWorkflow:
    """Fetch a workflow enforcing ownership."""
    from app.core.exceptions import NotFoundError
    from app.core.uuid_utils import parse_uuid

    workflow = session.get(AgentWorkflow, parse_uuid(workflow_id))
    if workflow is None or str(workflow.user_id) != str(user_id):
        raise NotFoundError("Workflow not found.")
    return workflow


def workflow_to_dict(workflow: AgentWorkflow) -> dict[str, Any]:
    """Serialize a workflow row for API responses."""
    return {
        "id": str(workflow.id),
        "trip_id": str(workflow.trip_id) if workflow.trip_id else None,
        "workflow_type": workflow.workflow_type,
        "status": workflow.status,
        "thread_id": workflow.thread_id,
        "current_node": workflow.current_node,
        "result": workflow.result,
        "error": workflow.error,
        "llm_used": workflow.llm_used,
        "started_at": workflow.started_at.isoformat(),
        "finished_at": workflow.finished_at.isoformat() if workflow.finished_at else None,
    }


def get_workflow_executions(session: Session, workflow: AgentWorkflow) -> list[dict[str, Any]]:
    """Return traced executions for a workflow."""
    return [
        {
            "id": str(e.id),
            "agent_name": e.agent_name,
            "node_name": e.node_name,
            "attempt": e.attempt,
            "status": e.status,
            "output": e.output,
            "tool_calls": e.tool_calls,
            "error": e.error,
            "llm_model": e.llm_model,
            "latency_ms": e.latency_ms,
            "started_at": e.started_at.isoformat(),
        }
        for e in sorted(workflow.executions, key=lambda x: (x.started_at, x.attempt))
    ]
