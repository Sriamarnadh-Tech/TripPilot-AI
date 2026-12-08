"""Evidence assessment engine unit tests (ported from the reference suite)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.evidence.assessment_engine import (
    assess_conflicts,
    assess_evidence,
    calculate_freshness,
    detect_claim_polarity,
    extract_provenance_root,
    filter_independent_corroboration,
    parse_timestamp,
)

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def make_evidence(**overrides) -> dict:
    """Base synthetic evidence report."""
    base = {
        "disruption_type": "weather",
        "affected_day": 1,
        "affected_activity_index": 0,
        "source": "synthetic_primary_source",
        "observed_at": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
        "confidence": 0.5,
        "source_reliability": 0.5,
        "claim": "Synthetic disruption report for policy testing.",
        "corroborating_sources": [],
        "conflicting_claims": [],
    }
    base.update(overrides)
    return base


def test_parse_timestamp_normalizes_to_utc():
    parsed = parse_timestamp("2026-01-15T17:30:00+05:30", "observed_at")
    assert parsed.utcoffset() == timedelta(0)
    assert parsed.hour == 12


def test_parse_timestamp_rejects_garbage():
    with pytest.raises(ValueError):
        parse_timestamp("not-a-timestamp", "observed_at")


def test_freshness_decay_by_event_type():
    weather = calculate_freshness(NOW - timedelta(hours=4), NOW, "weather")
    budget = calculate_freshness(NOW - timedelta(hours=4), NOW, "budget_change")
    # Weather decays much faster (4h half-life) than budget (48h).
    assert weather[0] < budget[0] < 1.0
    assert weather[2] == 4.0
    assert budget[2] == 48.0


def test_provenance_root_deduplication():
    independent, log = filter_independent_corroboration(
        "reuters",
        ["via reuters", "Reuters World", "AP News", "bbc feed: reuters"],
    )
    assert independent == ["AP News"]
    statuses = [entry["status"] for entry in log]
    assert statuses == [
        "filtered_shared_provenance",
        "filtered_shared_provenance",
        "accepted_independent",
        "filtered_shared_provenance",
    ]


def test_claim_polarity_detection():
    assert detect_claim_polarity("Museum closed due to flooding") == "negative"
    assert detect_claim_polarity("Museum reopened and operating normally") == "positive"
    assert detect_claim_polarity("Heavy traffic reported downtown") == "neutral"


def test_conflict_detection_direct_contradiction():
    has_conflict, details = assess_conflicts("Site closed today", ["Site is open and normal"])
    assert has_conflict
    assert details[0]["direct_contradiction"] is True


def test_future_timestamp_routes_to_verify():
    assessment = assess_evidence(
        make_evidence(observed_at=(NOW + timedelta(hours=1)).isoformat()), now=NOW
    )
    assert assessment["decision"] == "verify"
    assert "FUTURE_OBSERVATION_TIME" in assessment["reason_codes"]


def test_inverted_validity_window_routes_to_verify():
    assessment = assess_evidence(
        make_evidence(
            observed_at=(NOW - timedelta(hours=1)).isoformat(),
            valid_until=(NOW - timedelta(hours=2)).isoformat(),
        ),
        now=NOW,
    )
    assert assessment["status"] == "invalid_validity_window"


def test_expired_evidence_routes_to_verify():
    assessment = assess_evidence(
        make_evidence(
            observed_at=(NOW - timedelta(hours=2)).isoformat(),
            valid_until=(NOW - timedelta(minutes=5)).isoformat(),
        ),
        now=NOW,
    )
    assert assessment["decision"] == "verify"
    assert "VALIDITY_WINDOW_EXPIRED" in assessment["reason_codes"]


def test_conflicting_claims_force_warn_even_with_strong_evidence():
    assessment = assess_evidence(
        make_evidence(
            confidence=0.99,
            source_reliability=0.99,
            conflicting_claims=["Reports indicate normal conditions."],
        ),
        now=NOW,
    )
    assert assessment["decision"] == "warn"


def test_strong_recent_evidence_routes_to_repair():
    assessment = assess_evidence(
        make_evidence(confidence=0.95, source_reliability=0.95), now=NOW
    )
    assert assessment["decision"] == "repair"


def test_uncertain_evidence_routes_to_verify():
    assessment = assess_evidence(
        make_evidence(confidence=0.45, source_reliability=0.50), now=NOW
    )
    assert assessment["decision"] == "verify"
    assert assessment["status"] == "uncertain"


def test_weak_evidence_retains():
    assessment = assess_evidence(
        make_evidence(confidence=0.10, source_reliability=0.10), now=NOW
    )
    assert assessment["decision"] == "retain"


def test_syndicated_corroboration_does_not_inflate_score():
    # The primary source must be the same wire so syndicated copies are
    # recognized as dependent (different-name corroboration is not independence).
    solo = assess_evidence(
        make_evidence(source="reuters", confidence=0.7, source_reliability=0.8), now=NOW
    )
    syndicated = assess_evidence(
        make_evidence(
            source="reuters",
            confidence=0.7,
            source_reliability=0.8,
            corroborating_sources=["via reuters", "reuters wire: reuters"],
        ),
        now=NOW,
    )
    assert solo["components"]["evidence_score"] == syndicated["components"]["evidence_score"]


def test_independent_corroboration_increases_score():
    solo = assess_evidence(make_evidence(confidence=0.7, source_reliability=0.8), now=NOW)
    corroborated = assess_evidence(
        make_evidence(
            confidence=0.7,
            source_reliability=0.8,
            corroborating_sources=["independent_a", "independent_b"],
        ),
        now=NOW,
    )
    assert corroborated["components"]["evidence_score"] > solo["components"]["evidence_score"]


def test_invalid_input_raises():
    with pytest.raises(ValueError):
        assess_evidence({"source": "x", "confidence": "abc", "observed_at": "nope"}, now=NOW)


def test_components_exposed():
    assessment = assess_evidence(make_evidence(confidence=0.8), now=NOW)
    components = assessment["components"]
    for key in (
        "reported_confidence",
        "source_reliability",
        "freshness_score",
        "corroboration_score",
        "location_relevance",
        "evidence_score",
        "age_hours",
        "half_life_hours",
    ):
        assert key in components
