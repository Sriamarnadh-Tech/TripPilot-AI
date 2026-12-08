"""Safety-gated hybrid decision engine.

Preserved from the reference implementation and made model-registry aware:
1. Deterministic evidence assessment produces the rule decision.
2. The ML model (when a validated version is active) produces a recommendation.
3. Mandatory safety constraints run AFTER ML: future timestamps, inverted
   validity windows, expired evidence, and contradictory claims can never be
   overridden into REPAIR by ML or LLM output.
4. Divergence arbitration defaults to the safer action.

The decision is always recorded with reason codes and explanations.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.inference import predict_from_assessment
from app.services.evidence.assessment_engine import POLICY_VERSION, assess_evidence


def decide_hybrid_action(
    session: Session,
    evidence: dict[str, Any],
    now: Optional[datetime] = None,
    *,
    force_rule_only: bool = False,
) -> dict[str, Any]:
    """Evaluate a disruption report via rules + ML with safety overrides."""
    settings = get_settings()
    if now is None:
        now = datetime.now(timezone.utc)

    rule_assessment = assess_evidence(evidence, now=now)
    rule_decision = rule_assessment["decision"]
    rule_status = rule_assessment["status"]
    components = rule_assessment["components"]

    ml_result = None
    if not force_rule_only:
        disruption_type = str(evidence.get("disruption_type", "weather")).strip().casefold()
        ml_result = predict_from_assessment(session, rule_assessment, disruption_type)

    def _constraint(
        code: str,
        explanation: str,
        final: str,
        override_condition: bool,
    ) -> dict[str, Any]:
        """Uniform mandatory-safety-constraint result."""
        return {
            "final_action": final,
            "decision": final,
            "selected_action": final.upper(),
            "rule_decision": rule_decision,
            "rule_status": rule_status,
            "ml_recommendation": ml_result,
            "ml_available": ml_result is not None,
            "safety_override": bool(ml_result and override_condition),
            "reason_codes": [code],
            "explanation": explanation,
            "components": components,
            "policy_version": POLICY_VERSION,
            "model_version": ml_result.get("model_version") if ml_result else None,
        }

    # Constraint 1: future timestamps are a physical impossibility.
    if rule_status == "invalid_timestamp":
        return _constraint(
            "MANDATORY_SAFETY_FUTURE_TIMESTAMP",
            "Mandatory safety rule enforced: the report timestamp is in the future. "
            "ML prediction superseded.",
            "verify",
            ml_result is not None and ml_result["predicted_action"] != "verify",
        )

    # Constraint 2: validity window inverted.
    if rule_status == "invalid_validity_window":
        return _constraint(
            "MANDATORY_SAFETY_INVALID_WINDOW",
            "Mandatory safety rule enforced: evidence expires before its observation timestamp.",
            "verify",
            ml_result is not None and ml_result["predicted_action"] != "verify",
        )

    # Constraint 3: expired evidence cannot trigger unilateral repair.
    if rule_status == "expired":
        return _constraint(
            "MANDATORY_SAFETY_EXPIRED_EVIDENCE",
            "Mandatory safety rule enforced: the validity window has expired. Fresh "
            "verification is required before any repair.",
            "verify",
            ml_result is not None and ml_result["predicted_action"] == "repair",
        )

    # Constraint 4: unresolved contradictory claims require WARN.
    if rule_status == "conflicting":
        return _constraint(
            "MANDATORY_SAFETY_CONFLICT_GATED",
            "Mandatory safety rule enforced: significant contradictory claims detected. "
            "Automated repair is blocked until the conflict is resolved.",
            "warn",
            ml_result is not None and ml_result["predicted_action"] == "repair",
        )

    # Hybrid arbitration (no safety veto triggered).
    if ml_result is not None:
        ml_action = ml_result["predicted_action"]
        ml_conf = ml_result["confidence"]

        if rule_decision == ml_action:
            final_action = rule_decision
            reason_code = "POLICY_ML_CONVERGENCE"
            explanation = (
                f"Rule assessment and ML model agree on '{final_action.upper()}' "
                f"(ML confidence: {ml_conf:.2f})."
            )
        elif (
            rule_decision == "verify"
            and ml_action == "repair"
            and components["evidence_score"] >= 0.70
        ):
            final_action = "repair"
            reason_code = "ML_PROMOTED_BORDERLINE_REPAIR"
            explanation = (
                f"ML model promoted borderline evidence to REPAIR "
                f"(confidence {ml_conf:.2f}, evidence score {components['evidence_score']:.2f})."
            )
        elif rule_decision == "repair" and ml_action in ("retain", "verify"):
            final_action = "verify"
            reason_code = "SAFETY_CAUTION_DIVERGENCE"
            explanation = (
                f"Rules recommend REPAIR but ML recommends {ml_action.upper()}; routed "
                "to VERIFY for conservative safety."
            )
        else:
            final_action = rule_decision
            reason_code = "RULE_PRIMARY_SELECTION"
            explanation = (
                f"Selected rule-based action '{final_action.upper()}'; "
                f"ML suggested '{ml_action.upper()}'."
            )
    else:
        final_action = rule_decision
        reason_code = "RULE_FALLBACK_NO_MODEL"
        explanation = (
            f"Selected rule-based action '{final_action.upper()}' "
            "(no validated ML model available — safe fallback behavior)."
        )

    return {
        "final_action": final_action,
        "decision": final_action,
        "selected_action": final_action.upper(),
        "rule_decision": rule_decision,
        "rule_status": rule_status,
        "ml_recommendation": ml_result,
        "ml_available": ml_result is not None,
        "safety_override": False,
        "reason_codes": [reason_code],
        "explanation": explanation,
        "components": components,
        "policy_version": POLICY_VERSION,
        "model_version": ml_result.get("model_version") if ml_result else None,
    }
