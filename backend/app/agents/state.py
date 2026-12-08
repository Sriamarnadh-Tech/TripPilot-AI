"""Shared LangGraph workflow state definitions.

TypedDicts keep the graph nodes' inputs/outputs explicit and serializable so
workflow state can be persisted into ``agent_workflows.state_snapshot``.
"""

from __future__ import annotations

from typing import Any, Optional, TypedDict


class AgentTraceEntry(TypedDict, total=False):
    """One entry in the workflow execution trace."""

    step: str
    timestamp: str
    status: str
    message: str
    attempt: int
    details: dict[str, Any]


class PlanningWorkflowState(TypedDict, total=False):
    """State for the initial planning workflow.

    understand → research → normalize_rank → plan ⇄ validate (bounded retries)
    → finalize
    """

    request_text: str
    structured_spec: dict[str, Any]
    missing_information: list[str]
    understanding_mode: str          # llm | deterministic_fallback
    destination: Optional[str]
    geocode: dict[str, Any]
    discovery_result: dict[str, Any]
    research_summary: dict[str, Any]
    research_mode: str
    ranked_places: list[dict[str, Any]]
    itinerary: dict[str, Any]
    planning_mode: str               # llm | deterministic_fallback
    validation_errors: list[str]
    validation_feedback: Optional[str]
    plan_attempts: int
    max_plan_attempts: int
    itinerary_valid: bool
    finalized: bool
    outcome_missing_fields: Optional[list[str]]
    error: Optional[str]
    trace: list[AgentTraceEntry]


class DisruptionWorkflowState(TypedDict, total=False):
    """State for the disruption processing workflow.

    ingest_validate → assess → decide → (retain | warn | verify* | repair)
    """

    trip_id: str
    disruption_report_id: Optional[str]
    workflow_id: Optional[str]
    report: dict[str, Any]
    destination: str
    travelers: int
    budget: float
    current_itinerary: list[dict[str, Any]]
    current_revision: int
    current_revision_id: Optional[str]
    target_activity: dict[str, Any]
    structured_spec: dict[str, Any]
    repair_candidate_pool: list[dict[str, Any]]
    assessment: dict[str, Any]
    analyst_summary: dict[str, Any]
    analyst_mode: str
    decision: dict[str, Any]
    decision_record_id: Optional[str]
    verification_attempts: int
    max_verification_attempts: int
    verification_result: dict[str, Any]
    repair_candidates: list[dict[str, Any]]
    chosen_candidate: Optional[dict[str, Any]]
    repair_selection: dict[str, Any]
    repair_mode: str
    repair_result: dict[str, Any]
    repair_proposal_id: Optional[str]
    proposed_revision: Optional[int]
    outcome_status: str              # retained | warning_issued | repair_proposed | ...
    explanation: Optional[str]
    error: Optional[str]
    _now: Optional[str]
    trace: list[AgentTraceEntry]
