"""Optional Geoapify Places adapter (requires an API key).

Used only when ``PLACES_PROVIDER=geoapify`` and ``GEOAPIFY_API_KEY`` are set.
Preserved from the reference implementation because the free tier is a useful
secondary source; the default provider is OpenStreetMap/Overpass.
"""

from __future__ import annotations

import logging
from typing import Any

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

ATTRACTION_CATEGORIES = ["tourism.attraction", "entertainment.museum"]
RESTAURANT_CATEGORIES = ["catering.restaurant", "catering.cafe"]

GEOAPIFY_MAX_LIMIT = 50


async def discover(
    category: str,
    latitude: float,
    longitude: float,
    radius_m: int,
) -> list[dict[str, Any]]:
    """Discover places via Geoapify. Raises ProviderUnavailableError on failure."""
    settings = get_settings()
    if not settings.geoapify_api_key:
        raise ProviderUnavailableError("geoapify", "GEOAPIFY_API_KEY is not configured.")

    if category == "both":
        categories = ATTRACTION_CATEGORIES + RESTAURANT_CATEGORIES
    elif category in ("restaurants", "cafes"):
        categories = RESTAURANT_CATEGORIES
    else:
        categories = ATTRACTION_CATEGORIES

    params = {
        "categories": ",".join(categories),
        "filter": f"circle:{longitude},{latitude},{radius_m}",
        "bias": f"proximity:{longitude},{latitude}",
        "limit": GEOAPIFY_MAX_LIMIT,
        "lang": "en",
        "apiKey": settings.geoapify_api_key,
    }

    response = await request_with_retries(
        "GET",
        settings.geoapify_base_url,
        provider_key="geoapify",
        rate_limit_seconds=settings.geoapify_rate_limit_seconds,
        params=params,
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("geoapify", "Geoapify returned invalid JSON.") from exc

    features = data.get("features") or []
    places: list[dict[str, Any]] = []
    for feature in features:
        normalized = _normalize_feature(feature, latitude, longitude, category)
        if normalized is not None:
            places.append(normalized)

    logger.info("Geoapify discovery: %s raw -> %s valid places.", len(features), len(places))
    return places


def _normalize_feature(
    feature: dict[str, Any],
    center_latitude: float,
    center_longitude: float,
    requested_category: str,
) -> dict[str, Any] | None:
    """Normalize one Geoapify GeoJSON feature into the standard place dict."""
    properties = feature.get("properties") or {}
    geometry = feature.get("geometry") or {}
    coordinates = geometry.get("coordinates") or []
    if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
        return None

    lon = safe_float(coordinates[0])
    lat = safe_float(coordinates[1])
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None

    raw_categories = properties.get("categories") or []
    if isinstance(raw_categories, str):
        raw_categories = [raw_categories]
    categories = [str(c).strip() for c in raw_categories if c and str(c).strip()]

    is_restaurant = any(
        c.startswith(("catering.restaurant", "catering.cafe", "catering.fast_food", "catering.food_court"))
        for c in categories
    )
    is_attraction = any(
        c.startswith(("tourism.attraction", "entertainment.museum")) for c in categories
    )
    if requested_category in ("restaurants", "cafes") and not is_restaurant:
        return None
    if requested_category not in ("restaurants", "cafes") and not (is_restaurant or is_attraction):
        return None

    name = str(properties.get("name") or properties.get("address_line1") or "").strip()
    if not is_valid_place_name(name):
        return None

    place_category = "restaurant" if is_restaurant else "attraction"
    subcategory = None
    if place_category == "attraction":
        subcategory = detect_attraction_type(name, None, categories)

    contact = properties.get("contact") if isinstance(properties.get("contact"), dict) else {}
    catering = properties.get("catering") if isinstance(properties.get("catering"), dict) else {}
    opening = properties.get("opening_hours")

    fields = {
        "address": properties.get("formatted") or properties.get("address_line2"),
        "locality": properties.get("city") or properties.get("county"),
        "description": None,
        "opening_hours": {"raw": opening} if isinstance(opening, str) else None,
        "website": properties.get("website") or contact.get("website"),
        "phone": properties.get("phone") or contact.get("phone"),
        "image_refs": None,
        "subcategory": subcategory,
    }

    return {
        "provider_place_id": str(properties.get("place_id") or f"{lat:.6f},{lon:.6f}"),
        "provider": "geoapify",
        "name": name,
        "category": place_category,
        "subcategory": subcategory,
        "latitude": lat,
        "longitude": lon,
        "address": fields["address"],
        "locality": fields["locality"],
        "description": fields["description"],
        "opening_hours": fields["opening_hours"],
        "website": fields["website"],
        "phone": fields["phone"],
        "image_refs": fields["image_refs"],
        "source_attribution": "© Geoapify / OpenMapTiles",
        "data_completeness": completeness_score(fields),
        "verification_status": "provider_live",
        "cuisine": catering.get("cuisine"),
        "accessibility": None,
        "distance_km": haversine_km(center_latitude, center_longitude, lat, lon),
    }
