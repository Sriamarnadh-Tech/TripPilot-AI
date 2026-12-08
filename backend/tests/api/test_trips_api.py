"""Trip management API tests: CRUD, ownership, itineraries, revisions."""

from __future__ import annotations

TRIPS = "/api/v1/trips"

TRIP_PAYLOAD = {
    "destination": "Jaipur",
    "start_date": "2026-03-01",
    "end_date": "2026-03-03",
    "budget": 15000,
    "currency": "INR",
    "travelers": 2,
    "preferences": {
        "interests": ["history", "food"],
        "travel_style": "balanced",
        "daily_start_time": "09:00",
        "daily_end_time": "20:00",
        "accessibility_required": False,
    },
}


def test_create_trip_generates_itinerary(client, auth_headers):
    response = client.post(TRIPS, headers=auth_headers, json=TRIP_PAYLOAD)
    assert response.status_code == 201, response.text
    trip = response.json()
    assert trip["destination"] == "Jaipur"
    assert trip["current_revision_number"] == 1

    itinerary = client.get(
        f"{TRIPS}/{trip['id']}/itinerary/current", headers=auth_headers
    ).json()
    assert itinerary["is_current"] is True
    assert itinerary["is_original"] is True
    assert len(itinerary["days"]) == 3
    assert all(day["activities"] for day in itinerary["days"])
    # Curated fixture places must be marked as curated provenance.
    first_activity = itinerary["days"][0]["activities"][0]
    assert first_activity["is_real_place"] is True
    assert first_activity["data_source"]


def test_trip_validation_requires_dates(client, auth_headers):
    bad = {**TRIP_PAYLOAD, "start_date": "2026-03-05", "end_date": "2026-03-01"}
    response = client.post(TRIPS, headers=auth_headers, json=bad)
    assert response.status_code == 422


def test_trip_max_days_enforced(client, auth_headers):
    long_trip = {
        **TRIP_PAYLOAD,
        "start_date": "2026-03-01",
        "end_date": "2026-04-15",
    }
    response = client.post(TRIPS, headers=auth_headers, json=long_trip)
    assert response.status_code == 422


def test_list_trips_scoped_to_owner(client, auth_headers, sample_trip):
    response = client.get(TRIPS, headers=auth_headers)
    assert response.status_code == 200
    ids = [t["id"] for t in response.json()]
    assert sample_trip["id"] in ids


def test_get_trip_ownership_protection(client, auth_headers, sample_trip, second_user_headers):
    ok = client.get(f"{TRIPS}/{sample_trip['id']}", headers=auth_headers)
    assert ok.status_code == 200

    foreign = client.get(f"{TRIPS}/{sample_trip['id']}", headers=second_user_headers)
    assert foreign.status_code == 404


def test_update_trip(client, auth_headers, sample_trip):
    response = client.patch(
        f"{TRIPS}/{sample_trip['id']}",
        headers=auth_headers,
        json={"travelers": 3},
    )
    assert response.status_code == 200
    assert response.json()["travelers"] == 3


def test_update_trip_invalid_status_rejected(client, auth_headers, sample_trip):
    response = client.patch(
        f"{TRIPS}/{sample_trip['id']}",
        headers=auth_headers,
        json={"status": "flying"},
    )
    assert response.status_code == 422


def test_archive_trip(client, auth_headers, sample_trip):
    response = client.delete(f"{TRIPS}/{sample_trip['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["archived"] is True
    trip = client.get(f"{TRIPS}/{sample_trip['id']}", headers=auth_headers).json()
    assert trip["status"] == "archived"


def test_delete_trip_foreign_forbidden(client, auth_headers, sample_trip, second_user_headers):
    response = client.delete(f"{TRIPS}/{sample_trip['id']}", headers=second_user_headers)
    assert response.status_code == 404


def test_original_itinerary_preserved_after_changes(client, auth_headers, sample_trip):
    """The original snapshot must stay intact when a later revision lands."""
    trip_id = sample_trip["id"]
    original = client.get(f"{TRIPS}/{trip_id}/itinerary/original", headers=auth_headers).json()
    assert original["revision_number"] == 1

    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    disruption = client.post(
        f"{TRIPS}/{trip_id}/disruptions",
        headers=auth_headers,
        json={
            "report": {
                "disruption_type": "closure",
                "affected_day": 1,
                "affected_activity_index": 0,
                "source": "official_notice_board",
                "observed_at": (now - timedelta(minutes=10)).isoformat(),
                "valid_until": (now + timedelta(hours=4)).isoformat(),
                "confidence": 0.97,
                "source_reliability": 0.95,
                "claim": "Amber Palace closed for maintenance today.",
            }
        },
    )
    assert disruption.status_code == 200, disruption.text
    proposal_id = disruption.json().get("repair_proposal_id")
    if proposal_id:
        accept = client.post(
            f"{TRIPS}/{trip_id}/repairs/{proposal_id}/accept",
            headers=auth_headers,
            json={"expected_base_revision": 1},
        )
        assert accept.status_code == 200, accept.text

    original_after = client.get(f"{TRIPS}/{trip_id}/itinerary/original", headers=auth_headers).json()
    assert original_after["revision_number"] == 1
    # The original snapshot's DATA is preserved forever (role/current flags may
    # change once later revisions land, but the itinerary itself must not).
    assert original_after["days"] == original["days"]
    assert original_after["estimated_total_cost"] == original["estimated_total_cost"]

    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    assert current["revision_number"] >= original_after["revision_number"]


def test_revision_history_endpoint(client, auth_headers, sample_trip):
    response = client.get(f"{TRIPS}/{sample_trip['id']}/revisions", headers=auth_headers)
    assert response.status_code == 200
    revisions = response.json()["revisions"]
    assert len(revisions) >= 1
    assert revisions[0]["action"] == "initial_plan"


def test_manual_itinerary_update_persists_revision(client, auth_headers, sample_trip):
    trip_id = sample_trip["id"]
    current = client.get(f"{TRIPS}/{trip_id}/itinerary/current", headers=auth_headers).json()
    days = current["days"]
    assert len(days) >= 1
    days[0]["destination"] = sample_trip["destination"]
    for day in days:
        day_date = day.get("date") or day["activities"][0]["date"]
        day["date"] = day_date
        day.setdefault("destination", sample_trip["destination"])
        for act in day["activities"]:
            act["day_number"] = day["day_number"]
            act["date"] = day_date
    days[0]["activities"].append(
        {
            "day_number": days[0]["day_number"],
            "date": days[0]["date"],
            "start_time": "19:30",
            "duration_minutes": 60,
            "title": "Evening Rooftop Dinner",
            "category": "culinary",
            "estimated_cost": 400,
            "is_real_place": False,
            "planning_note": "Added manually in test",
        }
    )

    updated = client.put(
        f"{TRIPS}/{trip_id}/itinerary",
        headers=auth_headers,
        json={"days": days, "reason": "Added evening dinner stop"},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["revision_number"] == current["revision_number"] + 1
    titles = [a["title"] for a in body["days"][0]["activities"]]
    assert "Evening Rooftop Dinner" in titles


def test_request_correlation_id_header(client):
    res = client.get("/health", headers={"X-Request-ID": "test-cid-123"})
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID") == "test-cid-123"
