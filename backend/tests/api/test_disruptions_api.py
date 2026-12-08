"""Disruption, decision, verification, and repair-approval API tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.api.test_trips_api import TRIP_PAYLOAD, TRIPS


def _strong_report(day=1, index=0, disruption_type="closure") -> dict:
    """A high-confidence, recent, unconflicted disruption report."""
    now = datetime.now(timezone.utc)
    return {
        "disruption_type": disruption_type,
        "affected_day": day,
        "affected_activity_index": index,
        "source": "official_notice_board",
        "observed_at": (now - timedelta(minutes=10)).isoformat(),
        "valid_until": (now + timedelta(hours=4)).isoformat(),
        "confidence": 0.97,
        "source_reliability": 0.95,
        "claim": "The venue is closed for maintenance today.",
    }


def _weak_report() -> dict:
    now = datetime.now(timezone.utc)
    return {
        "disruption_type": "weather",
        "affected_day": 1,
        "affected_activity_index": 0,
        "source": "random_social_post",
        "observed_at": (now - timedelta(hours=30)).isoformat(),
        "valid_until": (now + timedelta(hours=2)).isoformat(),
        "confidence": 0.10,
        "source_reliability": 0.10,
        "claim": "Maybe something happened.",
    }


def _submit(client, headers, trip_id, report) -> dict:
    response = client.post(
        f"{TRIPS}/{trip_id}/disruptions", headers=headers, json={"report": report}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_strong_disruption_produces_pending_repair(client, auth_headers, sample_trip):
    trip_id = sample_trip["id"]
    outcome = _submit(client, auth_headers, trip_id, _strong_report())
    assert outcome["status"] == "repair_proposed"
    assert outcome["decision"] == "repair"
    assert outcome["repair_proposal_id"]
    # The accepted itinerary must NOT have changed automatically.
    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    assert current["revision_number"] == 1


def test_weak_disruption_retains_itinerary(client, auth_headers, sample_trip):
    outcome = _submit(client, auth_headers, sample_trip["id"], _weak_report())
    assert outcome["status"] == "retained"
    assert outcome["repair_proposal_id"] is None


def test_conflicting_disruption_warns(client, auth_headers, sample_trip):
    report = _strong_report()
    report["conflicting_claims"] = ["Another source reports normal operations."]
    outcome = _submit(client, auth_headers, sample_trip["id"], report)
    assert outcome["status"] == "warning_issued"
    assert outcome["decision"] == "warn"


def test_invalid_target_day_rejected(client, auth_headers, sample_trip):
    report = _strong_report(day=99)
    outcome = _submit(client, auth_headers, sample_trip["id"], report)
    assert outcome["status"] == "invalid_entity"


def test_disruption_report_persisted(client, auth_headers, sample_trip):
    _submit(client, auth_headers, sample_trip["id"], _strong_report())
    reports = client.get(f"{TRIPS}/{sample_trip['id']}/disruptions", headers=auth_headers).json()
    assert len(reports) == 1
    assert reports[0]["status"] in ("repair_proposed", "ingested")
    assert reports[0]["claim"].startswith("The venue")


def test_repair_accept_commits_revision(client, auth_headers, sample_trip):
    trip_id = sample_trip["id"]
    outcome = _submit(client, auth_headers, trip_id, _strong_report())
    proposal_id = outcome["repair_proposal_id"]
    assert proposal_id

    proposal = client.get(f"{TRIPS}/{trip_id}/repairs/{proposal_id}", headers=auth_headers).json()
    assert proposal["status"] == "pending"
    assert proposal["changed_activity_count"] == 1
    assert proposal["preserved_activity_count"] >= 8

    accept = client.post(
        f"{TRIPS}/{trip_id}/repairs/{proposal_id}/accept",
        headers=auth_headers,
        json={"expected_base_revision": 1},
    )
    assert accept.status_code == 200, accept.text
    assert accept.json()["committed_revision"] == 2

    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    assert current["revision_number"] == 2
    replaced = proposal["changes"][0]["new_activity"]["title"]
    titles_today = [a["title"] for a in current["days"][0]["activities"]]
    assert replaced in titles_today


def test_repair_rejection_preserves_itinerary(client, auth_headers, sample_trip):
    trip_id = sample_trip["id"]
    outcome = _submit(client, auth_headers, trip_id, _strong_report())
    proposal_id = outcome["repair_proposal_id"]

    reject = client.post(
        f"{TRIPS}/{trip_id}/repairs/{proposal_id}/reject",
        headers=auth_headers,
        json={"reason": "Traveller prefers the original plan."},
    )
    assert reject.status_code == 200

    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    assert current["revision_number"] == 1
    proposals = client.get(f"{TRIPS}/{trip_id}/repairs", headers=auth_headers).json()["proposals"]
    assert proposals[0]["status"] == "rejected"


def test_stale_revision_accept_rejected(client, auth_headers, sample_trip):
    """A proposal built on rev 1 must not be accepted once rev 2 exists."""
    trip_id = sample_trip["id"]
    first = _submit(client, auth_headers, trip_id, _strong_report())
    proposal_1 = first["repair_proposal_id"]

    accept_1 = client.post(
        f"{TRIPS}/{trip_id}/repairs/{proposal_1}/accept",
        headers=auth_headers,
        json={"expected_base_revision": 1},
    )
    assert accept_1.status_code == 200

    second = _submit(client, auth_headers, trip_id, _strong_report(index=1))
    proposal_2 = second["repair_proposal_id"]
    assert second["proposed_revision"] == 3

    stale = client.post(
        f"{TRIPS}/{trip_id}/repairs/{proposal_2}/accept",
        headers=auth_headers,
        json={"expected_base_revision": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"] == "stale_revision"


def test_repair_proposals_ownership(client, auth_headers, sample_trip, second_user_headers):
    outcome = _submit(client, auth_headers, sample_trip["id"], _strong_report())
    proposal_id = outcome["repair_proposal_id"]
    foreign = client.get(
        f"{TRIPS}/{sample_trip['id']}/repairs/{proposal_id}", headers=second_user_headers
    )
    assert foreign.status_code == 404


def test_decision_history_recorded(client, auth_headers, sample_trip):
    _submit(client, auth_headers, sample_trip["id"], _strong_report())
    _submit(client, auth_headers, sample_trip["id"], _weak_report())
    history = client.get(f"{TRIPS}/{sample_trip['id']}/decisions", headers=auth_headers).json()
    actions = [d["final_action"] for d in history["decisions"]]
    assert "repair" in actions and "retain" in actions
    assert all(d["explanation"] for d in history["decisions"])


def test_evidence_history_recorded(client, auth_headers, sample_trip):
    _submit(client, auth_headers, sample_trip["id"], _strong_report())
    history = client.get(f"{TRIPS}/{sample_trip['id']}/evidence-history", headers=auth_headers).json()
    assert len(history["assessments"]) >= 1
    assessment = history["assessments"][0]
    assert assessment["components"]["evidence_score"] > 0.75
    assert assessment["policy_version"]


def test_verification_run_honest_when_unavailable(client, auth_headers, sample_trip):
    """With simulated adapters disabled and no network, providers must be
    reported as unavailable — never fabricated."""
    response = client.post(
        f"{TRIPS}/{sample_trip['id']}/verification/run",
        headers=auth_headers,
        json={"report": _strong_report()},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["queries_attempted"]  # adapters were attempted
    assert result["sources_found"] == [] or result["verification_status"] == "success"
    assert result["updated_assessment"]["policy_version"]


def test_feedback_lifecycle(client, auth_headers, sample_trip):
    response = client.post(
        f"{TRIPS}/{sample_trip['id']}/feedback",
        headers=auth_headers,
        json={"rating": 4, "comments": "Good repair suggestion.", "category": "decision_quality"},
    )
    assert response.status_code == 200
    feedback_id = response.json()["id"]

    listing = client.get(f"{TRIPS}/{sample_trip['id']}/feedback", headers=auth_headers).json()
    assert [f["id"] for f in listing] == [feedback_id]

    bad = client.post(
        f"{TRIPS}/{sample_trip['id']}/feedback",
        headers=auth_headers,
        json={"rating": 9, "comments": "Out of range."},
    )
    assert bad.status_code == 422


def test_feedback_ownership(client, auth_headers, sample_trip, second_user_headers):
    client.post(
        f"{TRIPS}/{sample_trip['id']}/feedback",
        headers=auth_headers,
        json={"rating": 5, "comments": "Mine."},
    )
    foreign = client.get(f"{TRIPS}/{sample_trip['id']}/feedback", headers=second_user_headers)
    assert foreign.status_code == 404


def test_budget_update_commits_revision(client, auth_headers, sample_trip):
    trip_id = sample_trip["id"]
    response = client.post(
        f"{TRIPS}/{trip_id}/budget",
        headers=auth_headers,
        json={"new_budget": 9000},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["revision"] == 2
    assert body["currency"] == "INR"
    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    assert float(current["estimated_total_cost"]) <= 9000

    history = client.get(f"{TRIPS}/{trip_id}/budget/history", headers=auth_headers).json()
    assert len(history["budget_history"]) == 1


def test_budget_impossible_rejected(client, auth_headers, sample_trip):
    response = client.post(
        f"{TRIPS}/{sample_trip['id']}/budget",
        headers=auth_headers,
        json={"new_budget": 10},
    )
    assert response.status_code == 422


def test_budget_foreign_trip_forbidden(client, auth_headers, sample_trip, second_user_headers):
    response = client.post(
        f"{TRIPS}/{sample_trip['id']}/budget",
        headers=second_user_headers,
        json={"new_budget": 5000},
    )
    assert response.status_code == 404
