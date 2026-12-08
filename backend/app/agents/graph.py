"""LangGraph workflow graphs.

Two graphs are defined:

Initial planning:
    understand → research → validate_request → plan ⇄ validate (bounded retries)
    → finalize

Disruption processing:
    ingest_validate → assess → decide ─┬─ retain  → record
                                       ├─ warn    → notify
                                       ├─ verify  → verify_evidence → reassess
                                       │            → decide (bounded loop)
                                       └─ repair  → generate_candidates →
                                                    select_replacement →
                                                    validate_repair →
                                                    persist_proposal (awaiting
                                                    human approval)

Node functions are async and operate on a shared SQLAlchemy Session captured
via closure at graph-build time (one graph instance per workflow run).
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents.base import trace_append
from app.agents.destination_research import agent as research_agent
from app.agents.disruption_analyst import agent as analyst_agent
from app.agents.itinerary_planning.agent import build_llm_itinerary, validation_feedback_message
from app.agents.itinerary_repair import agent as repair_agent
from app.agents.state import DisruptionWorkflowState, PlanningWorkflowState
from app.agents.trip_understanding import agent as understanding_agent
from app.core.config import get_settings
from app.services.decision.hybrid_policy import decide_hybrid_action
from app.services.discovery.service import geocode_destination
from app.services.evidence.assessment_engine import assess_evidence
from app.services.repair.repair_engine import apply_repair
from app.services.validation.engine import validate_itinerary
from app.services.verification.engine import verify_disruption

logger = logging.getLogger(__name__)


# ===========================================================================
# INITIAL PLANNING GRAPH
# ===========================================================================


def build_planning_graph(session: Session, workflow_id_str: str) -> Any:
    """Build the initial planning StateGraph bound to a DB session."""
    from app.core.uuid_utils import parse_uuid
    from app.models.agent_execution import AgentWorkflow

    workflow = session.get(AgentWorkflow, parse_uuid(workflow_id_str))

    async def understand_node(state: PlanningWorkflowState) -> dict[str, Any]:
        spec = await understanding_agent.run(
            session, workflow,
            request_text=state["request_text"],
            known={
                "known_destination": state.get("structured_spec", {}).get("destination"),
                "known_start_date": state.get("structured_spec", {}).get("start_date"),
                "known_end_date": state.get("structured_spec", {}).get("end_date"),
                "known_budget": state.get("structured_spec", {}).get("budget"),
                "known_currency": state.get("structured_spec", {}).get("currency"),
            },
        )
        new_state: PlanningWorkflowState = {
            "structured_spec": spec.model_dump(mode="json"),
            "missing_information": spec.missing_information,
            "understanding_mode": "llm" if workflow.llm_used else "deterministic_fallback",
        }
        new_state["trace"] = trace_append(
            state, "understand",
            f"Trip specification extracted (mode={new_state['understanding_mode']}); "
            f"missing: {spec.missing_information}.",
        )
        return new_state

    async def research_node(state: PlanningWorkflowState) -> dict[str, Any]:
        spec = state["structured_spec"]
        destination = spec.get("destination")
        if not destination:
            return {
                "trace": trace_append(state, "research", "No destination available; skipping discovery."),
            }
        result = await research_agent.run(session, workflow, {**state, "destination": destination})
        return result

    async def validate_request_node(state: PlanningWorkflowState) -> dict[str, Any]:
        """Deterministic gate: essential fields must exist before planning."""
        spec = state.get("structured_spec", {})
        missing = [
            f for f in ("destination", "start_date", "end_date", "budget")
            if not spec.get(f)
        ]
        if missing:
            return {
                "finalized": True,
                "outcome_missing_fields": missing,
                "trace": trace_append(
                    state, "validate_request",
                    f"Missing essential fields: {missing}. Requesting them from the traveller "
                    "instead of inventing values.",
                    status="incomplete",
                ),
            }
        # Geocode once, deterministically.
        geo = await geocode_destination(spec["destination"])
        return {
            "geocode": geo,
            "destination": spec["destination"],
            "trace": trace_append(
                state, "validate_request",
                f"Request complete; geocoded via {geo.get('provider')} "
                f"(available={geo.get('provider_available')}).",
            ),
        }

    async def plan_node(state: PlanningWorkflowState) -> dict[str, Any]:
        proposal, mode = await build_llm_itinerary(session, workflow, state)
        return {
            "itinerary": proposal.model_dump(mode="json"),
            "planning_mode": mode,
            "trace": trace_append(state, "plan", f"Itinerary proposal built (mode={mode})."),
        }

    async def validate_node(state: PlanningWorkflowState) -> dict[str, Any]:
        from app.schemas.itinerary import ItineraryProposal

        proposal = ItineraryProposal.model_validate(state["itinerary"])
        spec = state["structured_spec"]
        report = validate_itinerary(
            proposal.days,
            spec.get("budget"),
            proposal.currency,
            travelers=int(spec.get("travelers") or 1),
        )
        if report.is_valid:
            return {
                "itinerary_valid": True,
                "validation_errors": [],
                "trace": trace_append(state, "validate", "Itinerary passed deterministic validation."),
            }
        errors = [e.message for e in report.errors]
        return {
            "itinerary_valid": False,
            "validation_errors": errors,
            "validation_feedback": validation_feedback_message(errors),
            "plan_attempts": int(state.get("plan_attempts", 1)) + 1,
            "trace": trace_append(
                state, "validate", f"Validation failed: {errors}", status="failed",
            ),
        }

    async def finalize_node(state: PlanningWorkflowState) -> dict[str, Any]:
        return {
            "finalized": True,
            "trace": trace_append(state, "finalize", "Planning workflow finalized."),
        }

    def route_after_request(state: PlanningWorkflowState) -> str:
        """Essential fields missing → finalize with missing info."""
        if state.get("outcome_missing_fields"):
            return "finalize"
        return "research"

    def route_after_validation(state: PlanningWorkflowState) -> str:
        """Valid → finalize; invalid → retry bounded times, else finalize with errors."""
        if state.get("itinerary_valid"):
            return "finalize"
        settings = get_settings()
        if int(state.get("plan_attempts", 1)) > settings.agent_max_validation_retries:
            return "finalize"
        return "plan"

    graph = StateGraph(PlanningWorkflowState)
    graph.add_node("understand", understand_node)
    graph.add_node("research", research_node)
    graph.add_node("validate_request", validate_request_node)
    graph.add_node("plan", plan_node)
    graph.add_node("validate", validate_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "understand")
    graph.add_edge("understand", "validate_request")
    graph.add_conditional_edges(
        "validate_request",
        route_after_request,
        {"research": "research", "finalize": "finalize"},
    )
    graph.add_edge("research", "plan")
    graph.add_edge("plan", "validate")
    graph.add_conditional_edges(
        "validate",
        route_after_validation,
        {"plan": "plan", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)

    checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)


# ===========================================================================
# DISRUPTION PROCESSING GRAPH
# ===========================================================================


def build_disruption_graph(
    session: Session,
    workflow_id_str: str,
    trip: Any,
) -> Any:
    """Build the disruption processing StateGraph bound to a DB session/trip."""
    from app.core.uuid_utils import parse_uuid
    from app.models.agent_execution import AgentWorkflow
    from app.services.disruption.service import persist_decision
    from app.services.repair.proposal_service import create_proposal

    workflow = session.get(AgentWorkflow, parse_uuid(workflow_id_str))

    async def ingest_validate_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Validate the affected day/activity against the current itinerary."""
        report = state["report"]
        itinerary = state["current_itinerary"]
        aff_day = int(report.get("affected_day", 1))
        aff_idx = int(report.get("affected_activity_index", 0))

        if aff_day < 1 or aff_day > len(itinerary):
            error = f"Affected day {aff_day} is outside the itinerary bounds (1-{len(itinerary)})."
            return {
                "outcome_status": "invalid_entity",
                "error": error,
                "trace": trace_append(state, "ingest_validate", error, status="rejected"),
            }
        day_activities = itinerary[aff_day - 1].get("activities", [])
        if aff_idx < 0 or aff_idx >= len(day_activities):
            error = f"Activity index {aff_idx} is outside day {aff_day} bounds."
            return {
                "outcome_status": "invalid_entity",
                "error": error,
                "trace": trace_append(state, "ingest_validate", error, status="rejected"),
            }
        target = day_activities[aff_idx]
        return {
            "target_activity": target,
            "trace": trace_append(
                state, "ingest_validate",
                f"Validated target: day {aff_day}, activity '{target.get('title')}'.",
            ),
        }

    async def assess_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Deterministic evidence assessment + analyst summary."""
        from app.services.disruption.service import persist_assessment

        assessment = assess_evidence(state["report"], now=state.get("_now"))
        assessment_row = persist_assessment(
            session, state["trip_id"], state.get("disruption_report_id"), assessment
        )
        summary = await analyst_agent.run(
            session, workflow,
            report=state["report"],
            assessment=assessment,
            affected_activity=state.get("target_activity", {}),
        )
        return {
            "assessment": assessment,
            "assessment_id": str(assessment_row.id),
            "analyst_summary": summary.model_dump(mode="json"),
            "analyst_mode": "llm" if workflow.llm_used else "deterministic_fallback",
            "trace": trace_append(
                state, "assess",
                f"Evidence assessed: score={assessment['components']['evidence_score']}, "
                f"rule decision={assessment['decision']}.",
            ),
        }

    async def decide_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Hybrid decision engine (rules + ML with safety overrides)."""
        decision = decide_hybrid_action(session, state["report"], now=state.get("_now"))
        record = persist_decision(session, state["trip_id"], state.get("disruption_report_id"), decision)
        return {
            "decision": decision,
            "decision_record_id": str(record.id),
            "trace": trace_append(
                state, "decide",
                f"Decision: {decision['final_action'].upper()} ({decision['explanation']})",
            ),
        }

    async def verify_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Run the nine-stage verification workflow and reassess."""
        attempt = int(state.get("verification_attempts", 0)) + 1
        verification = await verify_disruption(
            session,
            trip_id=state["trip_id"],
            evidence=state["report"],
            destination=state["destination"],
            target_activity=state.get("target_activity", {}),
            now=state.get("_now"),
        )
        updates: DisruptionWorkflowState = {
            "verification_attempts": attempt,
            "verification_result": {
                k: v for k, v in verification.items() if k != "augmented_evidence"
            },
        }
        if verification.get("verification_status") == "success" and verification.get("augmented_evidence"):
            updated = dict(state["report"])
            updated.update({
                k: v for k, v in verification["augmented_evidence"].items()
                if k in ("corroborating_sources", "confidence", "source_reliability",
                         "simulated_corroboration_used")
            })
            updates["report"] = updated
            reassessment = assess_evidence(updated, now=state.get("_now"))
            decision = decide_hybrid_action(session, updated, now=state.get("_now"))
            record = persist_decision(session, state["trip_id"], state.get("disruption_report_id"), decision)
            updates["assessment"] = reassessment
            updates["decision"] = decision
            updates["decision_record_id"] = str(record.id)
            updates["trace"] = trace_append(
                state, "reassess",
                f"Verification attempt {attempt}: new decision "
                f"'{decision['final_action'].upper()}' "
                f"(sources: {verification.get('sources_found')}).",
            )
        else:
            updates["trace"] = trace_append(
                state, "verify",
                f"Verification attempt {attempt}: sources unavailable or inconclusive.",
                status="inconclusive",
            )
        return updates

    async def record_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        decision = state.get("decision", {})
        return {
            "outcome_status": "retained" if decision.get("final_action") == "retain" else state.get("outcome_status", "retained"),
            "explanation": decision.get("explanation"),
            "trace": trace_append(state, "record", "Itinerary retained without modifications."),
        }

    async def notify_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        decision = state.get("decision", {})
        return {
            "outcome_status": "warning_issued",
            "explanation": decision.get("explanation"),
            "trace": trace_append(
                state, "notify",
                "Traveller notified of disruption warning; itinerary preserved pending review.",
            ),
        }

    async def generate_candidates_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Stage A: deterministic candidate generation for the affected slot."""
        from app.schemas.itinerary import ItineraryProposal
        from app.services.repair.repair_engine import generate_repair_candidates

        current = ItineraryProposal.model_validate({"days": state["current_itinerary"]})
        aff_day = int(state["report"].get("affected_day", 1))
        aff_idx = int(state["report"].get("affected_activity_index", 0))
        try:
            target = current.days[aff_day - 1].activities[aff_idx]
        except (IndexError, KeyError):
            return {
                "outcome_status": "repair_failed",
                "error": "Affected activity not found in itinerary.",
            }
        candidates = generate_repair_candidates(
            disruption_type=str(state["report"].get("disruption_type", "other")),
            activity=target,
            travelers=int(state.get("travelers", 1)),
            candidate_places=state.get("repair_candidate_pool"),
            max_cost=None,
        )
        return {
            "repair_candidates": candidates,
            "trace": trace_append(
                state, "generate_candidates",
                f"Stage A produced {len(candidates)} feasible replacement candidate(s).",
            ),
        }

    async def select_replacement_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Agent 5 selects a replacement (deterministic fallback supported)."""
        prefs = state.get("structured_spec", {})
        selection = await repair_agent.run(
            session, workflow,
            affected_activity=state.get("target_activity", {}),
            report=state["report"],
            candidates=state.get("repair_candidates", []),
            remaining_budget=state.get("budget"),
            accessibility_required=bool(prefs.get("accessibility_required")),
            interests=prefs.get("interests") or [],
        )
        chosen = None
        if selection.acceptable and selection.selected_candidate_index is not None:
            idx = selection.selected_candidate_index
            candidates = state.get("repair_candidates", [])
            if 0 <= idx < len(candidates):
                chosen = candidates[idx]
        return {
            "repair_selection": selection.model_dump(mode="json"),
            "repair_mode": "llm" if workflow.llm_used else "deterministic_fallback",
            "chosen_candidate": chosen,
            "trace": trace_append(
                state, "select_replacement",
                f"Repair agent selection: {selection.selection_rationale[:200]} "
                f"(mode={'llm' if workflow.llm_used else 'deterministic_fallback'}).",
            ),
        }

    async def validate_repair_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Stage B: apply the change deterministically and validate."""
        from app.schemas.itinerary import ItineraryProposal

        current = ItineraryProposal.model_validate({"days": state["current_itinerary"]})
        aff_day = int(state["report"].get("affected_day", 1))
        aff_idx = int(state["report"].get("affected_activity_index", 0))

        result = apply_repair(
            current,
            day_number=aff_day,
            activity_index=aff_idx,
            chosen=state.get("chosen_candidate"),
            disruption_type=str(state["report"].get("disruption_type", "other")),
            explanation_note=state.get("repair_selection", {}).get("selection_rationale", ""),
            traveler_count=int(state.get("travelers", 1)),
            candidate_places=state.get("repair_candidate_pool"),
            budget=Decimal(str(state["budget"])) if state.get("budget") is not None else None,
        )

        if not result["feasible"]:
            validation = result.get("validation")
            errors = [e.message for e in validation.errors] if validation else ["infeasible"]
            return {
                "outcome_status": "infeasible_repair",
                "error": f"Proposed repair failed validation: {errors}",
                "trace": trace_append(
                    state, "validate_repair", "Repair infeasible; last valid itinerary retained.",
                    status="rejected",
                ),
            }

        proposal = create_proposal(
            session,
            trip,
            proposed=result["proposed_itinerary"],
            changed_activities=result["changed_activities"],
            preserved_activities=result["preserved_activities"],
            estimated_cost_difference=result["estimated_cost_difference"],
            objective_score=result.get("objective_score"),
            validation=result["validation"].model_dump(mode="json") if result.get("validation") else None,
            explanation=result["explanation"],
            base_revision_number=int(state.get("current_revision", 0)),
            proposed_revision_number=int(state.get("current_revision", 0)) + 1,
            disruption_report_id=state.get("disruption_report_id"),
            decision_record_id=state.get("decision_record_id"),
            workflow_id=state.get("workflow_id"),
        )

        return {
            "outcome_status": "repair_proposed",
            "repair_proposal_id": str(proposal.id),
            "proposed_revision": int(state.get("current_revision", 0)) + 1,
            "repair_result": {
                "changes": result["changed_activities"],
                "preserved_count": len(result["preserved_activities"]),
                "cost_difference": str(result["estimated_cost_difference"]),
                "objective_score": result.get("objective_score"),
                "explanation": result["explanation"],
            },
            "explanation": result["explanation"],
            "trace": trace_append(
                state, "validate_repair",
                "Repair passed validation; proposal stored awaiting traveller approval.",
            ),
        }

    def route_after_validate(state: DisruptionWorkflowState) -> str:
        """Entity-invalid reports end the workflow immediately."""
        if state.get("outcome_status") == "invalid_entity":
            return END
        return "assess"

    def route_after_decision(state: DisruptionWorkflowState) -> str:
        """Branch on the hybrid decision, honoring bounded verification loops."""
        action = state.get("decision", {}).get("final_action", "retain")
        if action == "verify":
            if int(state.get("verification_attempts", 0)) < int(state.get("max_verification_attempts", 2)):
                return "verify"
            # Verification exhausted without resolution: warn conservatively.
            return "notify"
        if action == "retain":
            return "record"
        if action == "warn":
            return "notify"
        return "repair"

    def route_after_repair_selection(state: DisruptionWorkflowState) -> str:
        """If the agent rejected all candidates, fall back to notify."""
        selection = state.get("repair_selection", {})
        if not selection.get("acceptable") and not state.get("chosen_candidate"):
            return "notify"
        return "validate_repair"

    async def reassess_router_node(state: DisruptionWorkflowState) -> dict[str, Any]:
        """Neutral hub after verification; routing continues to decide."""
        return {}

    graph = StateGraph(DisruptionWorkflowState)
    graph.add_node("ingest_validate", ingest_validate_node)
    graph.add_node("assess", assess_node)
    graph.add_node("decide", decide_node)
    graph.add_node("verify", verify_node)
    graph.add_node("reassess_router", reassess_router_node)
    graph.add_node("record", record_node)
    graph.add_node("notify", notify_node)
    graph.add_node("generate_candidates", generate_candidates_node)
    graph.add_node("select_replacement", select_replacement_node)
    graph.add_node("validate_repair", validate_repair_node)

    graph.add_edge(START, "ingest_validate")
    graph.add_conditional_edges(
        "ingest_validate",
        route_after_validate,
        {"assess": "assess", END: END},
    )
    graph.add_edge("assess", "decide")
    graph.add_conditional_edges(
        "decide",
        route_after_decision,
        {
            "record": "record",
            "notify": "notify",
            "verify": "verify",
            "repair": "generate_candidates",
        },
    )
    graph.add_edge("verify", "reassess_router")
    graph.add_edge("reassess_router", "decide")

    graph.add_edge("generate_candidates", "select_replacement")
    graph.add_conditional_edges(
        "select_replacement",
        route_after_repair_selection,
        {"validate_repair": "validate_repair", "notify": "notify"},
    )
    graph.add_edge("validate_repair", END)
    graph.add_edge("record", END)
    graph.add_edge("notify", END)

    checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)
