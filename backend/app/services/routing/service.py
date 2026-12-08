"""Routing service: geocoding plus distance/duration with explicit provenance.

OSRM provides real road routes when reachable; otherwise a clearly-labeled
haversine approximation with a speed assumption is returned. Callers can
distinguish ``route_available`` results from ``approximate`` results.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.cache import cache_key, get_cache
from app.integrations.places.normalization import haversine_km
from app.integrations.routing import osrm
from app.services.discovery.service import geocode_destination

logger = logging.getLogger(__name__)

# Assumed average urban driving speed used ONLY for the labeled fallback.
FALLBACK_SPEED_KMH = 50.0


async def resolve_point(query: str) -> dict[str, Any]:
    """Resolve origin/destination text to coordinates (explicit provider info)."""
    return await geocode_destination(query)


async def get_route(
    origin: str | None = None,
    destination: str | None = None,
    *,
    origin_lat: Optional[float] = None,
    origin_lon: Optional[float] = None,
    dest_lat: Optional[float] = None,
    dest_lon: Optional[float] = None,
    profile: str = "driving",
) -> dict[str, Any]:
    """Compute distance and travel duration between two points.

    Returns:
        ``{"origin", "destination", "distance_km", "duration_minutes",
        "profile", "route_available", "approximate", "source", "notes"}``

    When OSRM is unavailable and coordinates are known, a haversine estimate
    is returned with ``approximate=True`` and an explicit note. When neither
    provider nor coordinates are usable, ``route_available=False`` is returned
    with no fabricated values.
    """
    settings = get_settings()
    notes: list[str] = []

    if (origin_lat is None or origin_lon is None) and origin:
        geo = await resolve_point(origin)
        if geo["provider_available"]:
            origin_lat, origin_lon = float(geo["latitude"]), float(geo["longitude"])
        else:
            notes.extend(geo["notes"])
    if (dest_lat is None or dest_lon is None) and destination:
        geo = await resolve_point(destination)
        if geo["provider_available"]:
            dest_lat, dest_lon = float(geo["latitude"]), float(geo["longitude"])
        else:
            notes.extend(geo["notes"])

    if None in (origin_lat, origin_lon, dest_lat, dest_lon):
        return {
            "origin": {"name": origin, "latitude": origin_lat, "longitude": origin_lon},
            "destination": {"name": destination, "latitude": dest_lat, "longitude": dest_lon},
            "distance_km": None,
            "duration_minutes": None,
            "profile": profile,
            "route_available": False,
            "approximate": False,
            "source": None,
            "notes": notes + ["Routing unavailable: could not resolve both endpoints."],
        }

    if settings.routing_provider == "osrm":
        cache = get_cache()
        key = cache_key("route", "osrm", profile, origin_lat, origin_lon, dest_lat, dest_lon)
        cached = cache.get(key)
        if isinstance(cached, dict):
            cached = dict(cached)
            cached["notes"] = notes + ["Result served from cache."]
            return cached
        try:
            route = await osrm.get_route(
                origin_lat, origin_lon, dest_lat, dest_lon, profile=profile
            )
            result = {
                "origin": {"name": origin, "latitude": origin_lat, "longitude": origin_lon},
                "destination": {"name": destination, "latitude": dest_lat, "longitude": dest_lon},
                "distance_km": route["distance_km"],
                "duration_minutes": route["duration_minutes"],
                "profile": profile,
                "route_available": True,
                "approximate": False,
                "source": "OSRM",
                "notes": notes,
            }
            cache.set(key, result, settings.routing_cache_ttl_seconds)
            return result
        except ProviderUnavailableError as exc:
            notes.append(f"OSRM unavailable ({exc}); using labeled haversine approximation.")

    distance_km = haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
    duration_minutes = round((distance_km / FALLBACK_SPEED_KMH) * 60.0, 1)
    return {
        "origin": {"name": origin, "latitude": origin_lat, "longitude": origin_lon},
        "destination": {"name": destination, "latitude": dest_lat, "longitude": dest_lon},
        "distance_km": distance_km,
        "duration_minutes": duration_minutes,
        "profile": profile,
        "route_available": True,
        "approximate": True,
        "source": "Haversine approximation",
        "notes": notes + [
            f"Durations assume {FALLBACK_SPEED_KMH:.0f} km/h straight-line speed and are approximations, not live routing.",
        ],
    }


def travel_minutes_from_route(route: dict[str, Any]) -> Optional[int]:
    """Extract a whole-minute travel estimate from a route result, or None."""
    duration = route.get("duration_minutes")
    if duration is None:
        return None
    return max(1, int(round(float(duration))))
