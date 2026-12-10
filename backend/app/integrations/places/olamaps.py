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


_TRANSIT_STOP_TYPES = frozenset(
    {"bus_station", "subway_station", "train_station", "transit_station", "light_rail_station", "parking"}
)


async def verify_place_in_destination(query: str, destination: str) -> dict[str, Any]:
    """Verify that ``query`` refers to a real place within ``destination``."""
    settings = get_settings()
    clean_query = query.strip()
    clean_dest = destination.strip()
    if not clean_query or not clean_dest:
        return {"verified": False, "message": "Place name and destination are required."}
    if not settings.ola_maps_api_key:
        raise ProviderUnavailableError("olamaps", "OLA_MAPS_API_KEY is not configured.")

    geo = await geocode(clean_dest, count=1)
    if not geo:
        return {"verified": False, "message": f"Could not resolve destination '{clean_dest}'."}
    dest_lat, dest_lon = float(geo[0]["latitude"]), float(geo[0]["longitude"])

    response = await request_with_retries(
        "GET",
        f"{settings.ola_maps_base_url.rstrip('/')}/places/v1/autocomplete",
        provider_key="olamaps",
        rate_limit_seconds=settings.ola_maps_rate_limit_seconds,
        params={
            "input": clean_query,
            "location": f"{dest_lat},{dest_lon}",
            "radius": 35000,
            "strictbounds": "true",
            "api_key": settings.ola_maps_api_key,
        },
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("olamaps", "Ola Maps autocomplete returned invalid JSON.") from exc

    query_tokens = [t for t in clean_query.casefold().split() if len(t) >= 2]
    wants_transit = any(w in clean_query.casefold() for w in ("station", "metro", "airport", "terminal", "parking"))

    matched_pred: Optional[dict[str, Any]] = None
    for pred in data.get("predictions") or []:
        if not isinstance(pred, dict):
            continue
        types = {str(t).casefold() for t in (pred.get("types") or [])}
        if not wants_transit and (types & _TRANSIT_STOP_TYPES):
            continue
        main_text = str(
            (pred.get("structured_formatting") or {}).get("main_text")
            or pred.get("description")
            or ""
        ).casefold()
        if not wants_transit and any(w in main_text for w in ("metro station", "bus stop", "railway station", "parking")):
            continue
        if query_tokens and all(tok in main_text for tok in query_tokens):
            matched_pred = pred
            break

    if matched_pred is None:
        return {
            "verified": False,
            "message": f"'{clean_query}' was not found as a verified place in {clean_dest}.",
        }

    matched_main = str(
        (matched_pred.get("structured_formatting") or {}).get("main_text") or ""
    ).strip()
    if matched_main.casefold() != clean_query.casefold():
        global_geo = await geocode(clean_query, count=1)
        if global_geo:
            g_lat, g_lon = float(global_geo[0]["latitude"]), float(global_geo[0]["longitude"])
            g_dist = haversine_km(dest_lat, dest_lon, g_lat, g_lon)
            if g_dist > 60.0:
                return {
                    "verified": False,
                    "message": (
                        f"'{clean_query}' is located in {global_geo[0].get('display_name') or 'another city'}, "
                        f"not in {clean_dest}."
                    ),
                }

    detail = await _fetch_place_details(str(matched_pred["place_id"]), asyncio.Semaphore(1))
    loc = ((detail or {}).get("geometry") or {}).get("location") or {}
    lat = safe_float(loc.get("lat"))
    lon = safe_float(loc.get("lng"))
    if lat is not None and lon is not None:
        dist = haversine_km(dest_lat, dest_lon, lat, lon)
        if dist > 45.0:
            return {
                "verified": False,
                "message": f"'{clean_query}' is {dist:.0f} km away and not in {clean_dest}.",
            }

    name = str(
        (detail or {}).get("name")
        or (matched_pred.get("structured_formatting") or {}).get("main_text")
        or clean_query
    )
    address = (detail or {}).get("formatted_address") or matched_pred.get("description") or clean_dest
    return {
        "verified": True,
        "place": {
            "name": name,
            "address": address,
            "latitude": lat,
            "longitude": lon,
            "types": (detail or {}).get("types") or matched_pred.get("types") or [],
        },
    }
