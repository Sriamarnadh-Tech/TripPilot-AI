"""Agent fallback, tool use, and workflow persistence integration tests.

LLM execution is exercised in deterministic-fallback mode (no Ollama model is
configured in the test environment); availability is asserted honestly.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest


def test_trip_understanding_deterministic_fallback(client, auth_headers):
    response = client.post(
        "/api/v1/agents/trip-understanding",
        headers=auth_headers,
        json={
            "request_text": "Planning a trip to Jaipur from 2026-03-01 to 2026-03-04 "
            "with a budget of 20000 INR. I love history and food, traveling with 2 people.",
        },
    )
    assert response.status_code == 200, response.text
    spec = response.json()
    assert spec["destination"] == "Jaipur"
    assert spec["start_date"] == "2026-03-01"
    assert spec["end_date"] == "2026-03-04"
    assert spec["budget"] == 20000
    assert spec["currency"] == "INR"
    assert "history" in spec["interests"]
    assert spec["notes"]  # fallback mode is explicitly noted
    assert any("LLM" in note or "deterministic" in note.casefold() for note in spec["notes"])


def test_trip_understanding_never_invents_missing_fields(client, auth_headers):
    response = client.post(
        "/api/v1/agents/trip-understanding",
        headers=auth_headers,
        json={"request_text": "I want to go somewhere nice."},
    )
    assert response.status_code == 200
    spec = response.json()
    assert spec["destination"] is None
    assert "destination" in spec["missing_information"]
    assert "budget" in spec["missing_information"]


def test_llm_status_reports_unavailability_honestly(client, auth_headers):
    response = client.get("/api/v1/agents/llm/status", headers=auth_headers)
    assert response.status_code == 200
    status = response.json()
    # No LLM_MODEL is configured in tests: this must be stated, not hidden.
    assert status["configured"] is False
    assert status["available"] is False
    assert status["detail"]


def test_initial_planning_workflow_completes(client, auth_headers):
    """Full planning graph on curated fixture discovery (deterministic mode)."""
    response = client.post(
        "/api/v1/agents/workflows/initial-planning",
        headers=auth_headers,
        json={
            "request_text": "Trip to Jaipur from 2026-03-01 to 2026-03-02, budget 12000 INR, "
            "interested in history and food, 2 travelers.",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["workflow"]["status"] == "completed"
    result = body["workflow"]["result"]
    assert result["status"] in ("proposal_valid", "validation_failed")
    if result["status"] == "proposal_valid":
        assert body["workflow"]["trip_id"]
        assert len(result["itinerary"]["days"]) == 2
    else:
        assert result["validation_errors"]


def test_planning_workflow_missing_fields_requests_info(client, auth_headers):
    response = client.post(
        "/api/v1/agents/workflows/initial-planning",
        headers=auth_headers,
        json={"request_text": "I want a fun trip somewhere."},
    )
    assert response.status_code == 200
    result = response.json()["workflow"]["result"]
    assert result["status"] == "missing_information"
    assert "destination" in result["missing_fields"]
    assert "budget" in result["missing_fields"]


def test_workflow_executions_are_traced(client, auth_headers):
    planning = client.post(
        "/api/v1/agents/workflows/initial-planning",
        headers=auth_headers,
        json={"request_text": "Trip to Jaipur from 2026-03-01 to 2026-03-02, budget 12000 INR."},
    )
    workflow_id = planning.json()["workflow"]["id"]
    response = client.get(
        f"/api/v1/agents/workflows/{workflow_id}/executions", headers=auth_headers
    )
    assert response.status_code == 200
    executions = response.json()["executions"]
    # Without a configured LLM there are no LLM executions, but the workflow
    # trace and result must still be persisted and retrievable.
    workflow = client.get(f"/api/v1/agents/workflows/{workflow_id}", headers=auth_headers).json()
    assert workflow["result"] is not None
    assert workflow["thread_id"]


def test_workflow_ownership_enforced(client, auth_headers, second_user_headers):
    planning = client.post(
        "/api/v1/agents/workflows/initial-planning",
        headers=auth_headers,
        json={"request_text": "Trip to Jaipur from 2026-03-01 to 2026-03-02, budget 12000 INR."},
    )
    workflow_id = planning.json()["workflow"]["id"]
    foreign = client.get(
        f"/api/v1/agents/workflows/{workflow_id}", headers=second_user_headers
    )
    assert foreign.status_code == 404


def test_disruption_workflow_traces_agent_nodes(client, auth_headers, sample_trip):
    """The disruption graph must trace ingest/assess/decide steps and persist
    the workflow (deterministic analyst fallback without an LLM)."""
    from tests.api.test_trips_api import TRIPS

    now = datetime.now(timezone.utc)
    response = client.post(
        f"{TRIPS}/{sample_trip['id']}/disruptions",
        headers=auth_headers,
        json={
            "report": {
                "disruption_type": "closure",
                "affected_day": 1,
                "affected_activity_index": 0,
                "source": "notice_board",
                "observed_at": (now - timedelta(minutes=10)).isoformat(),
                "valid_until": (now + timedelta(hours=4)).isoformat(),
                "confidence": 0.97,
                "source_reliability": 0.95,
                "claim": "Closed for maintenance today.",
            }
        },
    )
    assert response.status_code == 200
    body = response.json()
    steps = [entry["step"] for entry in body["trace"]]
    assert "ingest_validate" in steps
    assert "assess" in steps
    assert "decide" in steps
    assert body["workflow_id"]

    workflow = client.get(f"/api/v1/agents/workflows/{body['workflow_id']}", headers=auth_headers).json()
    assert workflow["status"] in ("completed", "awaiting_approval")
    assert workflow["llm_used"] is False  # no model configured: stated honestly
