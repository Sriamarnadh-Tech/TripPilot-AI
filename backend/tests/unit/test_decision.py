"""Hybrid decision engine unit tests: safety overrides and arbitration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.decision.hybrid_policy import decide_hybrid_action

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def make_report(**overrides) -> dict:
    base = {
        "disruption_type": "weather",
        "source": "primary_source",
        "observed_at": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
        "confidence": 0.95,
        "source_reliability": 0.95,
        "claim": "Severe weather reported.",
        "corroborating_sources": ["independent_one", "independent_two"],
        "conflicting_claims": [],
    }
    base.update(overrides)
    return base


def test_strong_evidence_without_model_falls_back_to_rules(db_session):
    decision = decide_hybrid_action(db_session, make_report(), now=NOW)
    assert decision["final_action"] == "repair"
    assert decision["ml_available"] is False
    assert "RULE_FALLBACK_NO_MODEL" in decision["reason_codes"]


def test_future_timestamp_safety_override(db_session):
    decision = decide_hybrid_action(
        db_session, make_report(observed_at=(NOW + timedelta(hours=1)).isoformat()), now=NOW
    )
    assert decision["final_action"] == "verify"
    assert decision["safety_override"] is False  # no ML to override, rule wins
    assert "MANDATORY_SAFETY_FUTURE_TIMESTAMP" in decision["reason_codes"]


def test_expired_evidence_never_repairs(db_session):
    decision = decide_hybrid_action(
        db_session,
        make_report(
            observed_at=(NOW - timedelta(hours=2)).isoformat(),
            valid_until=(NOW - timedelta(minutes=5)).isoformat(),
        ),
        now=NOW,
    )
    assert decision["final_action"] == "verify"
    assert "MANDATORY_SAFETY_EXPIRED_EVIDENCE" in decision["reason_codes"]


def test_conflicting_claims_gated_to_warn(db_session):
    decision = decide_hybrid_action(
        db_session, make_report(conflicting_claims=["Normal conditions reported."]), now=NOW
    )
    assert decision["final_action"] == "warn"
    assert "MANDATORY_SAFETY_CONFLICT_GATED" in decision["reason_codes"]


def test_weak_evidence_retains(db_session):
    decision = decide_hybrid_action(
        db_session,
        make_report(confidence=0.1, source_reliability=0.1, corroborating_sources=[]),
        now=NOW,
    )
    assert decision["final_action"] == "retain"


def test_decision_includes_components_and_policy_version(db_session):
    decision = decide_hybrid_action(db_session, make_report(), now=NOW)
    assert decision["components"]["evidence_score"] > 0
    assert decision["policy_version"]
