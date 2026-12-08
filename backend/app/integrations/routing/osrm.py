"""OSRM routing adapter for real road distances and durations."""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.http import request_with_retries

logger = logging.getLogger(__name__)

PROFILES = ("driving", "foot", "bike")


async def get_route(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
    *,
    profile: str = "driving",
) -> dict[str, Any]:
    """Query OSRM for the route between two coordinates.

    Returns:
        ``{"distance_km", "duration_minutes", "profile", "source": "osrm"}``
        Raises ProviderUnavailableError when OSRM is unreachable.
    """
    settings = get_settings()
    if profile not in PROFILES:
        profile = "driving"
    coordinates = (
        f"{origin_longitude:.6f},{origin_latitude:.6f};"
        f"{destination_longitude:.6f},{destination_latitude:.6f}"
    )
    url = f"{settings.osrm_base_url}/route/v1/{profile}/{coordinates}"
    response = await request_with_retries(
        "GET",
        url,
        provider_key="osrm",
        rate_limit_seconds=settings.osrm_rate_limit_seconds,
        params={"overview": "false", "alternatives": "false", "steps": "false"},
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("osrm", "OSRM returned invalid JSON.") from exc

    routes = data.get("routes") or []
    if data.get("code") != "Ok" or not routes:
        raise ProviderUnavailableError(
            "osrm", f"OSRM could not compute a route (code={data.get('code')})."
        )

    route = routes[0]
    distance_m = float(route.get("distance", 0.0))
    duration_s = float(route.get("duration", 0.0))
    return {
        "distance_km": round(distance_m / 1000.0, 3),
        "duration_minutes": round(duration_s / 60.0, 1),
        "profile": profile,
        "source": "osrm",
    }
