"""Overpass API adapter: real OpenStreetMap points of interest.

Category-to-tag mapping (open data, no API key required):

======================  =====================================================
Requested category      OSM filters
======================  =====================================================
attractions             tourism=attraction, historic=*
museums                 tourism=museum, tourism=gallery
restaurants             amenity=restaurant
cafes                   amenity=cafe
parks                   leisure=park, leisure=garden
nature                  leisure=nature_reserve, natural=beach, tourism=viewpoint
shopping                shop=mall/department_store/souvenir, amenity=marketplace
cultural                amenity=arts_centre, amenity=theatre, tourism=artwork
adventure               tourism=theme_park, leisure=water_park, tourism=aquarium
======================  =====================================================
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.http import request_with_retries
from app.integrations.places.normalization import (
    completeness_score,
    detect_attraction_type,
    is_valid_place_name,
    safe_float,
)

logger = logging.getLogger(__name__)

TIME_PATTERN = re.compile(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")

SELECTORS: dict[str, tuple[tuple[str, str], ...]] = {
    # (tag key, tag value or "*")
    "attractions": (("tourism", "attraction"), ("historic", "*")),
    "museums": (("tourism", "museum"), ("tourism", "gallery")),
    "restaurants": (("amenity", "restaurant"),),
    "cafes": (("amenity", "cafe"),),
    "parks": (("leisure", "park"), ("leisure", "garden")),
    "nature": (("leisure", "nature_reserve"), ("natural", "beach"), ("tourism", "viewpoint")),
    "viewpoints": (("tourism", "viewpoint"),),
    "shopping": (
        ("shop", "mall"),
        ("shop", "department_store"),
        ("shop", "souvenir"),
        ("amenity", "marketplace"),
    ),
    "cultural": (("amenity", "arts_centre"), ("amenity", "theatre"), ("tourism", "artwork")),
    "adventure": (("tourism", "theme_park"), ("leisure", "water_park"), ("tourism", "aquarium")),
}

# Categories recognized by the API layer.
SUPPORTED_CATEGORIES = frozenset(
    {"attractions", "restaurants", "cafes", "parks", "nature", "shopping", "cultural", "adventure", "museums", "both"}
)

RESTAURANT_CATEGORIES = frozenset({"restaurants", "cafes"})


def build_query(
    category: str,
    latitude: float,
    longitude: float,
    radius_m: int,
) -> str:
    """Compose an Overpass QL query for the requested category."""
    settings = get_settings()
    if category == "both":
        selector_keys = ["attractions", "restaurants", "cafes"]
    else:
        selector_keys = [category]

    filters: list[str] = []
    for key in selector_keys:
        for tag_key, tag_value in SELECTORS[key]:
            value_expr = tag_value if tag_value == "*" else f'"{tag_value}"'
            filters.append(
                f'  nwr["{tag_key}"={value_expr}]["name"](around:{radius_m},{latitude},{longitude});'
            )

    body = "\n".join(filters)
    return f"[out:json][timeout:25];\n(\n{body}\n);\nout center;"


def _parse_opening_hours(raw: Optional[str]) -> Optional[dict[str, str]]:
    """Extract a single daily range from an OSM opening_hours string when possible."""
    if not raw:
        return None
    match = TIME_PATTERN.search(raw)
    if match:
        return {"open": match.group(1), "close": match.group(2), "raw": raw.strip()}
    return {"raw": raw.strip()}


def _compose_address(tags: dict[str, str]) -> Optional[str]:
    """Build an address string from OSM addr:* tags when present."""
    parts = [
        tags.get("addr:street"),
        tags.get("addr:housenumber"),
        tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
    ]
    joined = ", ".join(str(p) for p in parts if p)
    return joined or None


def normalize_element(
    element: dict[str, Any],
    center_latitude: float,
    center_longitude: float,
    requested_category: str,
) -> Optional[dict[str, Any]]:
    """Normalize one Overpass element into the standard place dict.

    Returns None when the element has no usable name or coordinates.
    """
    tags: dict[str, str] = element.get("tags") or {}
    name = str(tags.get("name") or "").strip()
    if not name or not is_valid_place_name(name):
        return None

    latitude = safe_float(element.get("lat"))
    longitude = safe_float(element.get("lon"))
    if latitude is None or longitude is None:
        center = element.get("center") or {}
        latitude = safe_float(center.get("lat"))
        longitude = safe_float(center.get("lon"))
    if latitude is None or longitude is None:
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None

    osm_type = str(element.get("type", "node"))
    osm_id = element.get("id")
    if osm_id is None:
        return None
    provider_place_id = f"{osm_type}/{osm_id}"

    is_food = bool(tags.get("amenity") in ("restaurant", "cafe", "fast_food", "food_court"))
    category = "restaurant" if (requested_category in RESTAURANT_CATEGORIES or is_food) else "attraction"

    subcategory = None
    if category == "attraction":
        subcategory = detect_attraction_type(name, tags.get("historic"), [tags.get("tourism", "")])

    website = tags.get("website") or tags.get("contact:website")
    phone = tags.get("phone") or tags.get("contact:phone")

    image = tags.get("image")
    image_refs = [image] if isinstance(image, str) and image.startswith(("http://", "https://")) else None

    wheelchair = tags.get("wheelchair")

    fields = {
        "address": _compose_address(tags),
        "locality": tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
        "description": None,  # OSM does not provide descriptions; never invent one.
        "opening_hours": _parse_opening_hours(tags.get("opening_hours")),
        "website": website,
        "phone": phone,
        "image_refs": image_refs,
        "subcategory": subcategory,
    }

    place = {
        "provider_place_id": provider_place_id,
        "provider": "openstreetmap",
        "name": name,
        "category": category,
        "subcategory": subcategory,
        "latitude": latitude,
        "longitude": longitude,
        "address": fields["address"],
        "locality": fields["locality"],
        "description": fields["description"],
        "opening_hours": fields["opening_hours"],
        "website": website,
        "phone": phone,
        "image_refs": image_refs,
        "source_attribution": "© OpenStreetMap contributors",
        "data_completeness": completeness_score(fields),
        "verification_status": "provider_live",
        "cuisine": tags.get("cuisine"),
        "accessibility": {"wheelchair": wheelchair} if wheelchair else None,
        "distance_km": None,
    }
    return place


async def discover(
    category: str,
    latitude: float,
    longitude: float,
    radius_m: int,
) -> list[dict[str, Any]]:
    """Discover real OSM places around a coordinate.

    Returns:
        Normalized place dicts. Raises ProviderUnavailableError when the
        Overpass service cannot be reached; never substitutes fabricated data.
    """
    settings = get_settings()
    query = build_query(category, latitude, longitude, radius_m)
    response = await request_with_retries(
        "POST",
        settings.overpass_base_url,
        provider_key="overpass",
        rate_limit_seconds=settings.overpass_rate_limit_seconds,
        headers={
            "User-Agent": settings.osm_user_agent,
            "Content-Type": "text/plain",
        },
        json_body=None,
        params={"data": query},
        timeout_seconds=min(settings.http_timeout_seconds, 6.0),
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("overpass", "Overpass returned invalid JSON.") from exc

    elements = data.get("elements") if isinstance(data, dict) else None
    if not isinstance(elements, list):
        raise ProviderUnavailableError("overpass", "Overpass response had no elements.")

    places: list[dict[str, Any]] = []
    for element in elements:
        place = normalize_element(element, latitude, longitude, category)
        if place is None:
            continue
        from app.integrations.places.normalization import haversine_km

        place["distance_km"] = haversine_km(latitude, longitude, place["latitude"], place["longitude"])
        places.append(place)

    logger.info(
        "Overpass discovery: %s raw elements -> %s valid places (category=%s, radius=%sm).",
        len(elements), len(places), category, radius_m,
    )
    return places


async def check_place_exists(provider_place_id: str) -> Optional[dict[str, Any]]:
    """Re-query a single OSM element (used by closure verification adapters).

    Returns:
        Element tags if the element still exists, None if it cannot be found,
        and raises ProviderUnavailableError only when the service is down.
    """
    settings = get_settings()
    try:
        osm_type, osm_id = provider_place_id.split("/", 1)
    except ValueError:
        return None
    if osm_type not in ("node", "way", "relation"):
        return None

    query = f"[out:json][timeout:25];\n{osm_type}({osm_id});\nout tags;"
    try:
        response = await request_with_retries(
            "POST",
            settings.overpass_base_url,
            provider_key="overpass",
            rate_limit_seconds=settings.overpass_rate_limit_seconds,
            headers={"User-Agent": settings.osm_user_agent, "Content-Type": "text/plain"},
            params={"data": query},
        )
        data = response.json()
    except (ProviderUnavailableError, ValueError):
        raise
    elements = data.get("elements") or []
    if not elements:
        return None
    return elements[0].get("tags") or {}
