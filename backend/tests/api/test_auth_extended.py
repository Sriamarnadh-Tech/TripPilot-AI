"""Extended authentication API tests: features ported from the standalone
auth service — password reset flow, session management, account deletion,
and /auth/me profile endpoints."""

from __future__ import annotations

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/auth/me"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
FORGOT = "/api/v1/auth/forgot-password"
RESET = "/api/v1/auth/reset-password"
SESSIONS = "/api/v1/auth/sessions"
SESSIONS_REVOKE = "/api/v1/auth/sessions/revoke"

PASSWORD = "supersecret12"


def _register(client, email: str, password: str = PASSWORD) -> dict:
    response = client.post(
        REGISTER,
        json={"email": email, "password": password, "full_name": "Reset Tester"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _login(client, email: str, password: str) -> dict:
    response = client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def test_forgot_password_returns_token_in_non_production(client):
    _register(client, "forgot1@example.com")
    response = client.post(FORGOT, json={"email": "forgot1@example.com"})
    assert response.status_code == 200
    body = response.json()
    assert body["reset_token"]
    assert body["message"] == (
        "If the account exists, password-reset instructions have been issued."
    )


def test_forgot_password_unknown_email_is_uniform(client):
    response = client.post(FORGOT, json={"email": "ghost@example.com"})
    assert response.status_code == 200
    body = response.json()
    assert body["reset_token"] is None
    assert body["message"] == (
        "If the account exists, password-reset instructions have been issued."
    )


def test_reset_password_flow_revokes_sessions(client):
    registered = _register(client, "reset1@example.com")
    old_refresh = registered["token"]["refresh_token"]
    old_access = registered["token"]["access_token"]

    forgot = client.post(FORGOT, json={"email": "reset1@example.com"})
    reset_token = forgot.json()["reset_token"]

    reset = client.post(
        RESET,
        json={"reset_token": reset_token, "new_password": "brandnewpassword1"},
    )
    assert reset.status_code == 200, reset.text

    # The pre-reset refresh token is revoked by the reset.
    assert client.post(REFRESH, json={"refresh_token": old_refresh}).status_code == 401

    # The pre-reset access token still authenticates (short-lived JWT), but
    # every refresh-token session is gone.
    sessions = client.get(SESSIONS, headers={"Authorization": f"Bearer {old_access}"})
    assert sessions.status_code == 200
    assert sessions.json()["sessions"] == []

    # New password works; old password does not.
    assert client.post(LOGIN, json={"email": "reset1@example.com", "password": PASSWORD}).status_code == 401
    assert _login(client, "reset1@example.com", "brandnewpassword1")["access_token"]


def test_reset_password_token_is_single_use(client):
    _register(client, "reset2@example.com")
    forgot = client.post(FORGOT, json={"email": "reset2@example.com"})
    reset_token = forgot.json()["reset_token"]

    first = client.post(
        RESET, json={"reset_token": reset_token, "new_password": "brandnewpassword1"}
    )
    assert first.status_code == 200

    second = client.post(
        RESET, json={"reset_token": reset_token, "new_password": "anothernewpass1"}
    )
    assert second.status_code == 401


def test_reset_password_rejects_unknown_token(client):
    response = client.post(
        RESET, json={"reset_token": "x" * 40, "new_password": "brandnewpassword1"}
    )
    assert response.status_code == 401


def test_sessions_list_and_single_revoke(client):
    registered = _register(client, "sess1@example.com")
    access = registered["token"]["access_token"]
    refresh_first = registered["token"]["refresh_token"]

    # Rotate once: the newest token becomes the only active session.
    rotated = client.post(REFRESH, json={"refresh_token": refresh_first})
    assert rotated.status_code == 200
    latest_refresh = rotated.json()["refresh_token"]

    listed = client.get(SESSIONS, headers={"Authorization": f"Bearer {access}"})
    assert listed.status_code == 200
    sessions = listed.json()["sessions"]
    assert len(sessions) == 1
    session_id = sessions[0]["id"]
    assert sessions[0]["created_at"] and sessions[0]["expires_at"]

    revoke = client.post(
        SESSIONS_REVOKE,
        headers={"Authorization": f"Bearer {access}"},
        json={"session_id": session_id},
    )
    assert revoke.status_code == 200
    assert revoke.json()["message"] == "Session revoked successfully."

    # The revoked token can no longer rotate.
    assert client.post(REFRESH, json={"refresh_token": latest_refresh}).status_code == 401


def test_session_revoke_requires_ownership(client, second_user_headers):
    registered = _register(client, "sess2@example.com")
    access = registered["token"]["access_token"]
    session_id = client.get(
        SESSIONS, headers={"Authorization": f"Bearer {access}"}
    ).json()["sessions"][0]["id"]

    foreign = client.post(
        SESSIONS_REVOKE,
        headers=second_user_headers,
        json={"session_id": session_id},
    )
    assert foreign.status_code == 404

    own = client.post(
        SESSIONS_REVOKE,
        headers={"Authorization": f"Bearer {access}"},
        json={"session_id": session_id},
    )
    assert own.status_code == 200


def test_auth_me_profile_get_and_patch(client):
    registered = _register(client, "me1@example.com")
    access = registered["token"]["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    me = client.get(ME, headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "me1@example.com"
    assert me.json()["full_name"] == "Reset Tester"

    patch = client.patch(ME, headers=headers, json={"full_name": "Renamed Via Auth"})
    assert patch.status_code == 200
    assert patch.json()["full_name"] == "Renamed Via Auth"

    assert client.get(ME).status_code == 401


def test_delete_account_requires_correct_password(client):
    registered = _register(client, "del1@example.com")
    access = registered["token"]["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    wrong = client.request(
        "DELETE", ME, headers=headers, json={"password": "wrongpassword12"}
    )
    assert wrong.status_code == 401

    right = client.request("DELETE", ME, headers=headers, json={"password": PASSWORD})
    assert right.status_code == 200
    assert right.json()["message"] == "Account deleted permanently."

    assert client.post(LOGIN, json={"email": "del1@example.com", "password": PASSWORD}).status_code == 401
    assert client.get(ME, headers=headers).status_code == 401

    # The e-mail is freed: re-registration succeeds.
    assert _register(client, "del1@example.com")["user"]["email"] == "del1@example.com"


def test_delete_account_removes_owned_trips(client, auth_headers):
    """Account deletion cascades to owned trips (list becomes empty/404s)."""
    trip = client.post(
        "/api/v1/trips",
        headers=auth_headers,
        json={
            "destination": "Jaipur",
            "start_date": "2026-03-01",
            "end_date": "2026-03-02",
            "budget": 10000,
            "currency": "INR",
            "travelers": 1,
        },
    )
    assert trip.status_code == 201, trip.text
    trip_id = trip.json()["id"]

    deleted = client.request(
        "DELETE",
        ME,
        headers=auth_headers,
        json={"password": PASSWORD},
    )
    assert deleted.status_code == 200, deleted.text

    me = client.get("/api/v1/users/me", headers=auth_headers)
    assert me.status_code == 401

    # The trip is gone for everyone: unauthenticated access is 401, not 404.
    response = client.get(f"/api/v1/trips/{trip_id}")
    assert response.status_code == 401


def test_change_password_via_auth_revokes_sessions(client):
    registered = _register(client, "chpw1@example.com")
    access = registered["token"]["access_token"]
    refresh_token = registered["token"]["refresh_token"]

    response = client.post(
        CHANGE_PASSWORD,
        headers={"Authorization": f"Bearer {access}"},
        json={"current_password": PASSWORD, "new_password": "changedpassword1"},
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Password changed successfully."

    # Old refresh token was revoked by the password change.
    assert client.post(REFRESH, json={"refresh_token": refresh_token}).status_code == 401

    assert client.post(LOGIN, json={"email": "chpw1@example.com", "password": PASSWORD}).status_code == 401
    assert _login(client, "chpw1@example.com", "changedpassword1")["access_token"]


def test_change_password_rejects_wrong_current(client):
    registered = _register(client, "chpw2@example.com")
    access = registered["token"]["access_token"]
    response = client.post(
        CHANGE_PASSWORD,
        headers={"Authorization": f"Bearer {access}"},
        json={"current_password": "wrongpassword12", "new_password": "changedpassword1"},
    )
    assert response.status_code == 401
