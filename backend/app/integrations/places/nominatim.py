"""Nominatim geocoding adapter.

Follows the Nominatim usage policy: identifying User-Agent, bounded request
rate, and a proper ``Accept-Language``/result-limit configuration.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.http import request_with_retries
from app.integrations.places.normalization import safe_float

logger = logging.getLogger(__name__)


async def geocode(query: str, *, count: int = 5) -> list[dict[str, Any]]:
    """Geocode a free-text place query via Nominatim.

    Returns:
        A list of result dicts with keys: name, latitude, longitude,
        display_name, locality, provider. Results are real provider data or
        an exception is raised.
    """
    settings = get_settings()
    response = await request_with_retries(
        "GET",
        f"{settings.nominatim_base_url}/search",
        provider_key="nominatim",
        rate_limit_seconds=settings.nominatim_rate_limit_seconds,
        headers={
            "User-Agent": settings.osm_user_agent,
            "Accept": "application/json",
        },
        params={
            "q": query,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": max(1, min(count, 10)),
        },
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("nominatim", "Nominatim returned invalid JSON.") from exc

    results: list[dict[str, Any]] = []
    for item in data if isinstance(data, list) else []:
        lat = safe_float(item.get("lat"))
        lon = safe_float(item.get("lon"))
        if lat is None or lon is None:
            continue
        address = item.get("address") or {}
        results.append(
            {
                "name": str(item.get("name") or query),
                "latitude": lat,
                "longitude": lon,
                "display_name": item.get("display_name"),
                "locality": (
                    address.get("city")
                    or address.get("town")
                    or address.get("village")
                    or address.get("state_district")
                ),
                "provider": "nominatim",
            }
        )
    return results


async def reverse_geocode(latitude: float, longitude: float) -> Optional[str]:
    """Resolve a human-readable place name from coordinates, or None."""
    settings = get_settings()
    try:
        response = await request_with_retries(
            "GET",
            f"{settings.nominatim_base_url}/reverse",
            provider_key="nominatim",
            rate_limit_seconds=settings.nominatim_rate_limit_seconds,
            headers={
                "User-Agent": settings.osm_user_agent,
                "Accept": "application/json",
            },
            params={
                "lat": latitude,
                "lon": longitude,
                "format": "jsonv2",
            },
        )
        data = response.json()
    except (ProviderUnavailableError, ValueError):
        return None
    return data.get("display_name")
