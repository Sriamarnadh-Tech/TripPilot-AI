"""Ola Maps Geocoding and Places API adapter.

Uses the official Ola Maps REST APIs (``/places/v1/geocode``,
``/places/v1/nearbysearch``, ``/places/v1/details``) authenticated with
``OLA_MAPS_API_KEY``. Never fabricates coordinates or venue metadata.
"""

from __future__ import annotations

import asyncio
import logging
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

_OLA_TYPES_BY_CATEGORY: dict[str, tuple[str, ...]] = {
    "attractions": ("tourist_attraction", "museum"),
    "museums": ("museum",),
    "restaurants": ("restaurant",),
    "cafes": ("cafe",),
    "parks": ("park",),
    "nature": ("park", "natural_feature"),
    "shopping": ("shopping_mall",),
    "cultural": ("museum", "tourist_attraction"),
    "adventure": ("amusement_park", "zoo"),
    "both": ("tourist_attraction", "restaurant"),
}

_LOCALITY_TYPE_PRIORITY = (
    "locality",
    "administrative_area_level_2",
    "administrative_area_level_1",
    "sublocality",
)


def _locality_rank(types: list[str]) -> int:
    """Prefer city/locality results over postal codes when geocoding."""
    type_set = {t.casefold() for t in types}
    for idx, t in enumerate(_LOCALITY_TYPE_PRIORITY):
        if t in type_set:
            return idx
    if "postal_code" in type_set:
        return 99
    return 50


async def geocode(query: str, *, count: int = 5) -> list[dict[str, Any]]:
    """Forward-geocode a destination via Ola Maps ``/places/v1/geocode``."""
    settings = get_settings()
    if not settings.ola_maps_api_key:
        raise ProviderUnavailableError("olamaps", "OLA_MAPS_API_KEY is not configured.")

    response = await request_with_retries(
        "GET",
        f"{settings.ola_maps_base_url.rstrip('/')}/places/v1/geocode",
        provider_key="olamaps",
        rate_limit_seconds=settings.ola_maps_rate_limit_seconds,
        params={
            "address": query,
            "language": "en",
            "api_key": settings.ola_maps_api_key,
        },
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("olamaps", "Ola Maps geocode returned invalid JSON.") from exc

    raw_results = data.get("geocodingResults") or []
    sorted_results = sorted(
        [r for r in raw_results if isinstance(r, dict)],
        key=lambda r: _locality_rank(r.get("types") or []),
    )

    out: list[dict[str, Any]] = []
    for item in sorted_results[: max(1, min(count, 10))]:
        loc = (item.get("geometry") or {}).get("location") or {}
        lat = safe_float(loc.get("lat"))
        lon = safe_float(loc.get("lng"))
        if lat is None or lon is None:
            continue
        name = str(item.get("name") or query)
        formatted = item.get("formatted_address") or name
        out.append(
            {
                "name": name,
                "latitude": lat,
                "longitude": lon,
                "display_name": formatted,
                "locality": name if "postal_code" not in (item.get("types") or []) else None,
                "provider": "olamaps",
            }
        )
    return out


async def _fetch_place_details(place_id: str, semaphore: asyncio.Semaphore) -> Optional[dict[str, Any]]:
    """Fetch full place details (including coordinates) for one Ola Maps place_id."""
    settings = get_settings()
    async with semaphore:
        try:
            response = await request_with_retries(
                "GET",
                f"{settings.ola_maps_base_url.rstrip('/')}/places/v1/details",
                provider_key="olamaps",
                rate_limit_seconds=settings.ola_maps_rate_limit_seconds,
                params={
                    "place_id": place_id,
                    "api_key": settings.ola_maps_api_key,
                },
            )
            data = response.json()
        except (ProviderUnavailableError, ValueError) as exc:
            logger.debug("Ola Maps details failed for %s: %s", place_id, exc)
            return None
    result = data.get("result")
    return result if isinstance(result, dict) else None


def _extract_locality(address_components: list[dict[str, Any]]) -> Optional[str]:
    """Extract city/locality name from Ola Maps address_components."""
    for target_type in ("locality", "administrative_area_level_2", "administrative_area_level_1"):
        for comp in address_components:
            if target_type in (comp.get("types") or []):
                val = comp.get("long_name") or comp.get("short_name")
                if val:
                    return str(val)
    return None


async def discover(
    category: str,
    latitude: float,
    longitude: float,
    radius_m: int,
) -> list[dict[str, Any]]:
    """Discover real POIs via Ola Maps Nearby Search + Place Details."""
    settings = get_settings()
    if not settings.ola_maps_api_key:
        raise ProviderUnavailableError("olamaps", "OLA_MAPS_API_KEY is not configured.")

    ola_types = _OLA_TYPES_BY_CATEGORY.get(category, _OLA_TYPES_BY_CATEGORY["both"])
    effective_radius = max(radius_m, 15000)

    seen_ids: set[str] = set()
    candidates: list[tuple[dict[str, Any], str]] = []

    for ola_type in ola_types:
        try:
            response = await request_with_retries(
                "GET",
                f"{settings.ola_maps_base_url.rstrip('/')}/places/v1/nearbysearch",
                provider_key="olamaps",
                rate_limit_seconds=settings.ola_maps_rate_limit_seconds,
                params={
                    "layers": "venue",
                    "types": ola_type,
                    "location": f"{latitude},{longitude}",
                    "radius": effective_radius,
                    "limit": 12,
                    "api_key": settings.ola_maps_api_key,
                },
            )
            data = response.json()
        except (ProviderUnavailableError, ValueError) as exc:
            logger.warning("Ola Maps nearbysearch (%s) failed: %s", ola_type, exc)
            continue

        for pred in data.get("predictions") or []:
            if not isinstance(pred, dict):
                continue
            pid = str(pred.get("place_id") or "").strip()
            if not pid or pid in seen_ids:
                continue
            name = str(
                (pred.get("structured_formatting") or {}).get("main_text")
                or pred.get("description")
                or ""
            ).strip()
            if not name or not is_valid_place_name(name):
                continue
            seen_ids.add(pid)
            candidates.append((pred, ola_type))

    if not candidates:
        return []

    semaphore = asyncio.Semaphore(6)
    detail_tasks = [_fetch_place_details(pred["place_id"], semaphore) for pred, _ in candidates[:20]]
    details_list = await asyncio.gather(*detail_tasks)

    places: list[dict[str, Any]] = []
    for (pred, ola_type), detail in zip(candidates[:20], details_list):
        if not detail:
            continue
        loc = (detail.get("geometry") or {}).get("location") or {}
        lat = safe_float(loc.get("lat"))
        lon = safe_float(loc.get("lng"))
        if lat is None or lon is None:
            continue

        name = str(
            detail.get("name")
            or (pred.get("structured_formatting") or {}).get("main_text")
            or ""
        ).strip()
        if not name or not is_valid_place_name(name):
            continue

        detail_types = [str(t).casefold() for t in (detail.get("types") or pred.get("types") or [])]
        is_food = ola_type in ("restaurant", "cafe") or any(
            t in ("restaurant", "cafe", "food", "bakery") for t in detail_types
        )
        norm_cat = "restaurant" if is_food else "attraction"
        subcat = None
        if norm_cat == "attraction":
            subcat = detect_attraction_type(name, ola_type, detail_types)

        address = detail.get("formatted_address") or pred.get("description")
        locality = _extract_locality(detail.get("address_components") or [])
        website = detail.get("website") or None
        phone = detail.get("formatted_phone_number") or None
        opening_hours = detail.get("opening_hours") if isinstance(detail.get("opening_hours"), dict) else None
        dist_km = round(haversine_km(latitude, longitude, lat, lon), 3)

        fields = {
            "address": address,
            "locality": locality,
            "description": None,
            "opening_hours": opening_hours,
            "website": website,
            "phone": phone,
            "image_refs": None,
            "subcategory": subcat,
        }
        places.append(
            {
                "provider_place_id": str(pred["place_id"]),
                "provider": "olamaps",
                "name": name,
                "category": norm_cat,
                "subcategory": subcat or ola_type,
                "latitude": lat,
                "longitude": lon,
                "address": address,
                "locality": locality,
                "description": None,
                "opening_hours": opening_hours,
                "website": website,
                "phone": phone,
                "image_refs": None,
                "source_attribution": "Ola Maps",
                "data_completeness": completeness_score(fields),
                "verification_status": "provider_live",
                "cuisine": None,
                "accessibility": None,
                "distance_km": dist_km,
            }
        )

    return places
