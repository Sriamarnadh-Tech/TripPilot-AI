"""Pytest configuration: isolated test database, settings, and client fixtures.

Test-environment principles:
- No network: discovery/weather/routing services are monkeypatched with
  controlled provider fixtures (never confused with production data).
- SQLite file database per test run; the production primary DB is PostgreSQL.
- ML model storage redirected to a temp directory.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Environment must be configured BEFORE any app module imports settings.
# ---------------------------------------------------------------------------
_TMP_DIR = tempfile.mkdtemp(prefix="trippilot_tests_")
# Forward slashes keep the SQLite URL valid on Windows.
_TMP_POSIX = Path(_TMP_DIR).as_posix()
# A pre-set DATABASE_URL (e.g. PostgreSQL) is respected; tests default to an
# isolated SQLite file so the suite never touches a real database.
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP_POSIX}/test.db")
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789abcdef"
os.environ["APP_ENVIRONMENT"] = "testing"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["LOG_FORMAT"] = "text"
os.environ["ML_MODEL_DIR"] = str(Path(_TMP_DIR) / "ml_models")
os.environ["BENCHMARK_RESULTS_PATH"] = str(Path(_TMP_DIR) / "benchmark_results.json")
os.environ["EVALUATION_RESULTS_PATH"] = str(Path(_TMP_DIR) / "evaluation_results.json")
os.environ["VERIFICATION_ALLOW_SIMULATED_ADAPTERS"] = "false"
os.environ["REDIS_URL"] = ""
os.environ["ACCOUNT_ACTIVATION_REQUIRED"] = "false"

import shutil  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.database import create_db_engine, get_db, reset_engine  # noqa: E402
import app.models  # noqa: E402,F401  (populate Base.metadata before create_all)

_settings = get_settings()

_test_engine = create_db_engine(_settings)
_test_session_factory = sessionmaker(bind=_test_engine, expire_on_commit=False, autoflush=False)


@pytest.fixture(autouse=True)
def _fresh_database():
    """Provide a clean schema for every test."""
    Base.metadata.drop_all(_test_engine)
    Base.metadata.create_all(_test_engine)
    yield
    Base.metadata.drop_all(_test_engine)


@pytest.fixture
def db_session():
    """A plain session for service-level tests."""
    from app.ml.inference import reset_bundle_cache

    reset_bundle_cache()
    session = _test_session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture
def client(monkeypatch):
    """TestClient with the DB dependency bound to the test engine and
    controlled (offline) provider fixtures."""
    from app.integrations.cache import reset_cache
    from app.ml.inference import reset_bundle_cache

    reset_cache()
    reset_bundle_cache()
    reset_engine()
    import app.db.database as db_mod

    db_mod._engine = _test_engine
    db_mod._session_factory = _test_session_factory

    from app.main import app as fastapi_app

    def _override_get_db():
        session = _test_session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    fastapi_app.dependency_overrides[get_db] = _override_get_db

    # Controlled provider fixtures: deterministic curated discovery, no network.
    from app.integrations.places import catalog as curated_catalog
    from app.integrations.places.catalog import curated_to_discovered

    async def _fake_discovery(destination, **kwargs):
        places = [
            curated_to_discovered(p, destination)
            for p in curated_catalog.get_catalog_places(destination, "both", 30)
        ]
        return {
            "success": True,
            "destination": destination,
            "resolved_location": destination,
            "center": None,
            "radius_m": kwargs.get("radius_m", 7000),
            "category": "both",
            "count": len(places),
            "places": places,
            "provider": "curated_catalog",
            "provider_available": False,
            "notes": ["Controlled test fixture: curated catalog, no network."],
        }

    from app.api.v1.endpoints import disruptions as disruptions_ep
    from app.api.v1.endpoints import trips as trips_ep
    from app.agents.destination_research import agent as research_agent

    monkeypatch.setattr(trips_ep, "discover_places_with_curated_fallback", _fake_discovery)
    monkeypatch.setattr(disruptions_ep, "discover_places_with_curated_fallback", _fake_discovery)
    monkeypatch.setattr(research_agent, "discover_places", _fake_discovery)

    with TestClient(fastapi_app) as test_client:
        yield test_client

    fastapi_app.dependency_overrides.clear()


def _teardown_module() -> None:
    """Remove temp artifacts after the test session."""
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture
def auth_headers(client) -> dict[str, str]:
    """Register + login a user, returning Authorization headers."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "traveller@example.com", "password": "supersecret12", "full_name": "Traveller"},
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "traveller@example.com", "password": "supersecret12"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_trip(client, auth_headers) -> dict:
    """A created trip with a committed itinerary (curated fixture places)."""
    response = client.post(
        "/api/v1/trips",
        headers=auth_headers,
        json={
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
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def second_user_headers(client) -> dict[str, str]:
    """Headers for a second, unrelated user (ownership tests)."""
    client.post(
        "/api/v1/auth/register",
        json={"email": "other@example.com", "password": "supersecret12"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "other@example.com", "password": "supersecret12"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}
