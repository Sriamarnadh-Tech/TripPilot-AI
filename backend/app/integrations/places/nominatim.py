"""Nominatim geocoding adapter.

Follows the Nominatim usage policy: identifying User-Agent, bounded request
rate, and a proper ``Accept-Language``/result-limit configuration.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.http import request_with_retries
from app.integrations.places.normalization import (
    completeness_score,
    detect_attraction_type,
    haversine_km,
    is_valid_place_name,
    safe_float,
)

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


_NOMINATIM_POI_TERMS: dict[str, tuple[str, ...]] = {
    "attractions": ("fort", "museum", "temple", "palace", "monument"),
    "museums": ("museum", "gallery"),
    "restaurants": ("restaurant",),
    "cafes": ("cafe",),
    "parks": ("park", "garden"),
    "nature": ("park", "lake", "beach", "viewpoint"),
    "shopping": ("market", "mall", "bazaar"),
    "cultural": ("museum", "temple", "theatre", "fort"),
    "adventure": ("theme park", "water park", "zoo", "fort"),
    "both": ("fort", "museum", "temple", "park", "restaurant", "cafe"),
}


async def discover_pois(
    category: str,
    latitude: float,
    longitude: float,
    radius_m: int,
    *,
    destination: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Discover real OSM points of interest via Nominatim search.

    Used as a live OpenStreetMap fallback when Overpass is unreachable.
    Respects Nominatim's rate limit and never fabricates data.
    """
    settings = get_settings()
    effective_radius = max(radius_m, 20000)
    delta_lat = max(effective_radius / 111320.0, 0.18)
    delta_lon = max(effective_radius / (111320.0 * max(math.cos(math.radians(latitude)), 0.2)), 0.18)
    viewbox = (
        f"{longitude - delta_lon:.5f},{latitude + delta_lat:.5f},"
        f"{longitude + delta_lon:.5f},{latitude - delta_lat:.5f}"
    )

    terms = _NOMINATIM_POI_TERMS.get(category, _NOMINATIM_POI_TERMS["both"])
    places: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    dest_clean = (destination or "").strip()

    for term in terms:
        query_str = f"{term} in {dest_clean}" if dest_clean else term
        params: dict[str, Any] = {
            "q": query_str,
            "viewbox": viewbox,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": 10,
        }
        if not dest_clean:
            params["bounded"] = 1
        try:
            response = await request_with_retries(
                "GET",
                f"{settings.nominatim_base_url}/search",
                provider_key="nominatim",
                rate_limit_seconds=settings.nominatim_rate_limit_seconds,
                headers={
                    "User-Agent": settings.osm_user_agent,
                    "Accept": "application/json",
                },
                params=params,
            )
            data = response.json()
        except (ProviderUnavailableError, ValueError) as exc:
            logger.debug("Nominatim POI search for '%s' failed: %s", query_str, exc)
            continue

        for item in data if isinstance(data, list) else []:
            name = str(item.get("name") or "").strip()
            if not name or not is_valid_place_name(name):
                continue
            lat = safe_float(item.get("lat"))
            lon = safe_float(item.get("lon"))
            if lat is None or lon is None:
                continue
            dist_km = round(haversine_km(latitude, longitude, lat, lon), 3)
            if dist_km * 1000 > effective_radius:
                continue
            osm_type = str(item.get("osm_type") or "node")
            osm_id = item.get("osm_id")
            if osm_id is None:
                continue
            provider_place_id = f"{osm_type}/{osm_id}"
            if provider_place_id in seen_ids:
                continue
            seen_ids.add(provider_place_id)

            item_class = str(item.get("class") or "").casefold()
            item_type = str(item.get("type") or "").casefold()
            if item_type in ("administrative", "city", "town", "village", "college", "school", "hotel", "guest_house", "hostel"):
                if term not in ("restaurant", "cafe"):
                    continue
            is_food = term in ("restaurant", "cafe") or item_type in ("restaurant", "cafe", "fast_food")
            norm_cat = "restaurant" if is_food else "attraction"
            subcat = None
            if norm_cat == "attraction":
                subcat = detect_attraction_type(name, item_type, [item_class, term])

            addr = item.get("address") or {}
            locality = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district")
            address_str = item.get("display_name")

            fields = {
                "address": address_str,
                "locality": locality,
                "description": None,
                "opening_hours": None,
                "website": None,
                "phone": None,
                "image_refs": None,
                "subcategory": subcat,
            }
            places.append(
                {
                    "provider_place_id": provider_place_id,
                    "provider": "openstreetmap",
                    "name": name,
                    "category": norm_cat,
                    "subcategory": subcat or (item_type if item_type else None),
                    "latitude": lat,
                    "longitude": lon,
                    "address": address_str,
                    "locality": locality,
                    "description": None,
                    "opening_hours": None,
                    "website": None,
                    "phone": None,
                    "image_refs": None,
                    "source_attribution": "© OpenStreetMap contributors",
                    "data_completeness": completeness_score(fields),
                    "verification_status": "provider_live",
                    "cuisine": None,
                    "accessibility": None,
                    "distance_km": dist_km,
                }
            )

    return places
