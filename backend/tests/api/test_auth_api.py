"""Authentication API tests: registration, login, rotation, reuse, logout."""

from __future__ import annotations

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
LOGOUT_ALL = "/api/v1/auth/logout-all"
ME = "/api/v1/users/me"


def test_register_success(client):
    response = client.post(
        REGISTER,
        json={"email": "new@example.com", "password": "supersecret12", "full_name": "New User"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "new@example.com"
    assert body["activation_required"] is False
    assert body["token"]["access_token"]
    assert body["token"]["refresh_token"]


def test_register_duplicate_email(client):
    client.post(REGISTER, json={"email": "dup@example.com", "password": "supersecret12"})
    response = client.post(REGISTER, json={"email": "dup@example.com", "password": "supersecret12"})
    assert response.status_code == 409


def test_register_short_password_rejected(client):
    response = client.post(REGISTER, json={"email": "short@example.com", "password": "short"})
    assert response.status_code == 422


def test_login_success_and_me(client):
    client.post(REGISTER, json={"email": "me@example.com", "password": "supersecret12"})
    login = client.post(LOGIN, json={"email": "me@example.com", "password": "supersecret12"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get(ME, headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "me@example.com"


def test_login_invalid_password(client):
    client.post(REGISTER, json={"email": "badpw@example.com", "password": "supersecret12"})
    response = client.post(LOGIN, json={"email": "badpw@example.com", "password": "wrongpassword1"})
    assert response.status_code == 401


def test_login_unknown_email_same_error(client):
    known = client.post(LOGIN, json={"email": "ghost@example.com", "password": "whatever123"})
    assert known.status_code == 401
    assert known.json()["message"] == "Invalid e-mail or password."


def test_me_unauthorized_without_token(client):
    response = client.get(ME)
    assert response.status_code == 401


def test_me_rejects_garbage_token(client):
    response = client.get(ME, headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_refresh_token_rotation(client):
    register = client.post(REGISTER, json={"email": "rot@example.com", "password": "supersecret12"})
    refresh_token = register.json()["token"]["refresh_token"]

    first = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert first.status_code == 200
    new_refresh = first.json()["refresh_token"]
    assert new_refresh != refresh_token

    # The old token must no longer be exchangeable (single rotation use).
    second = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert second.status_code == 401

    # Presenting the rotated token again is REUSE: the whole family, including
    # the latest legitimate token, is revoked as a theft response.
    third = client.post(REFRESH, json={"refresh_token": new_refresh})
    assert third.status_code == 401


def test_refresh_token_reuse_revokes_family(client):
    register = client.post(REGISTER, json={"email": "reuse@example.com", "password": "supersecret12"})
    refresh_token = register.json()["token"]["refresh_token"]

    first = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert first.status_code == 200
    latest = first.json()["refresh_token"]

    # Reuse of the ALREADY-ROTATED token: family must be revoked.
    reuse = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert reuse.status_code == 401

    # The legitimate latest token is dead too (family revocation).
    stolen = client.post(REFRESH, json={"refresh_token": latest})
    assert stolen.status_code == 401


def test_logout_revokes_refresh_token(client):
    register = client.post(REGISTER, json={"email": "out@example.com", "password": "supersecret12"})
    refresh_token = register.json()["token"]["refresh_token"]
    logout = client.post(LOGOUT, json={"refresh_token": refresh_token})
    assert logout.status_code == 200
    assert logout.json()["revoked"] is True
    after = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert after.status_code == 401


def test_logout_all_revokes_every_session(client):
    register = client.post(REGISTER, json={"email": "all@example.com", "password": "supersecret12"})
    access = register.json()["token"]["access_token"]
    refresh1 = register.json()["token"]["refresh_token"]
    refresh2 = client.post(REFRESH, json={"refresh_token": refresh1}).json()["refresh_token"]

    response = client.post(LOGOUT_ALL, headers={"Authorization": f"Bearer {access}"})
    assert response.status_code == 200
    assert response.json()["revoked_sessions"] >= 2

    assert client.post(REFRESH, json={"refresh_token": refresh1}).status_code == 401
    assert client.post(REFRESH, json={"refresh_token": refresh2}).status_code == 401


def test_change_password(client, auth_headers):
    response = client.post(
        "/api/v1/users/me/change-password",
        headers=auth_headers,
        json={"current_password": "supersecret12", "new_password": "newsupersecret12"},
    )
    assert response.status_code == 200
    old_login = client.post(LOGIN, json={"email": "traveller@example.com", "password": "supersecret12"})
    assert old_login.status_code == 401
    new_login = client.post(LOGIN, json={"email": "traveller@example.com", "password": "newsupersecret12"})
    assert new_login.status_code == 200


def test_update_profile(client, auth_headers):
    response = client.patch(
        "/api/v1/users/me",
        headers=auth_headers,
        json={"full_name": "Renamed Traveller"},
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Renamed Traveller"


def test_account_activation_policy(monkeypatch):
    """With activation required, accounts cannot sign in until activated."""
    from app.core.config import get_settings
    from app.core.exceptions import AuthorizationError
    from app.db.database import session_scope
    import pytest

    settings = get_settings()
    # get_settings is lru_cached: patching the instance attribute affects all
    # readers for the duration of this test.
    monkeypatch.setattr(settings, "account_activation_required", True, raising=False)

    import app.services.auth.account_service as account_service

    with session_scope() as session:
        user, activation_token = account_service.register_user(
            session,
            email="activation@example.com",
            password="supersecret12",
        )
        assert activation_token is not None
        assert user.activation_status == "pending"

        with pytest.raises(AuthorizationError):
            account_service.authenticate_user(
                session, email="activation@example.com", password="supersecret12"
            )

        account_service.activate_account(session, token=activation_token)
        activated = account_service.authenticate_user(
            session, email="activation@example.com", password="supersecret12"
        )
        assert activated.is_active
