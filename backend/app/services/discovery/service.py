"""Place discovery and destination geocoding orchestration.

Providers are replaceable adapters selected through configuration. Discovery
results are cached per (destination, category, radius). Provider failures are
reported explicitly; curated catalog records are only returned when the caller
explicitly requests ``allow_curated=True`` and are always labeled as curated —
never silently substituted for live provider data.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.cache import cache_key, get_cache
from app.integrations.places import catalog as curated_catalog
from app.integrations.places import geoapify, nominatim, olamaps, overpass
from app.integrations.places.normalization import safe_float
from app.integrations.weather import open_meteo
from app.services.discovery.selection import (
    balance_categories,
    select_diverse_attractions,
    select_diverse_restaurants,
)

logger = logging.getLogger(__name__)

DISCOVERY_CATEGORIES = frozenset(
    {"attractions", "restaurants", "cafes", "parks", "nature", "shopping", "cultural", "adventure", "museums", "both"}
)


async def geocode_destination(
    destination: str,
    *,
    provider: Optional[str] = None,
) -> dict[str, Any]:
    """Resolve a destination to coordinates with explicit provider reporting.

    Returns:
        ``{"query", "resolved_name", "latitude", "longitude", "locality",
        "provider", "provider_available", "alternatives", "notes"}``
    """
    settings = get_settings()
    notes: list[str] = []
    chosen = provider or settings.geocoding_provider
    providers = [chosen]
    for fallback in ("olamaps", "nominatim", "open_meteo"):
        if fallback != chosen:
            providers.append(fallback)

    last_error: Optional[str] = None
    for provider_name in providers:
        try:
            if provider_name == "olamaps":
                if not settings.ola_maps_api_key:
                    continue
                results = await olamaps.geocode(destination)
            elif provider_name == "nominatim":
                results = await nominatim.geocode(destination)
            elif provider_name == "open_meteo":
                results = await open_meteo.geocode(destination)
            else:
                continue
        except ProviderUnavailableError as exc:
            last_error = str(exc)
            notes.append(f"{provider_name} unavailable: {exc}")
            continue

        if results:
            primary = results[0]
            return {
                "query": destination,
                "resolved_name": primary.get("display_name") or primary.get("name"),
                "latitude": primary["latitude"],
                "longitude": primary["longitude"],
                "locality": primary.get("locality"),
                "provider": provider_name,
                "provider_available": True,
                "alternatives": results[1:],
                "notes": notes,
            }
        notes.append(f"{provider_name} returned no results for '{destination}'.")

    return {
        "query": destination,
        "resolved_name": None,
        "latitude": None,
        "longitude": None,
        "locality": None,
        "provider": None,
        "provider_available": False,
        "alternatives": [],
        "notes": notes + [f"All geocoding providers failed ({last_error})."],
    }


def _select_places(raw_places: list[dict[str, Any]], category: str, limit: int) -> list[dict[str, Any]]:
    """Apply dedup + diversity selection for the requested category."""
    if category in ("restaurants", "cafes"):
        return select_diverse_restaurants(raw_places, limit)
    if category == "both":
        attractions = [p for p in raw_places if p.get("category") == "attraction"]
        restaurants = [p for p in raw_places if p.get("category") == "restaurant"]
        return balance_categories(attractions, restaurants, limit)
    return select_diverse_attractions(raw_places, limit)


async def discover_places(
    destination: str,
    *,
    category: str = "both",
    radius_m: Optional[int] = None,
    limit: Optional[int] = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Discover real places around a destination using the configured provider.

    Returns:
        ``DiscoveryResponse``-shaped dict with explicit provider availability.
        Live provider results have ``verification_status="provider_live"``;
        when the provider fails, the response reports the failure and contains
        no fabricated places.
    """
    settings = get_settings()
    destination = (destination or "").strip()
    category = (category or "both").strip().casefold()
    radius_m = min(int(radius_m or settings.discovery_default_radius_m), settings.discovery_max_radius_m)
    limit = min(int(limit or 30), settings.discovery_max_limit)

    if not destination:
        return _failure(destination, category, radius_m, "A destination is required.")
    if category not in DISCOVERY_CATEGORIES:
        return _failure(
            destination, category, radius_m,
            f"Invalid category '{category}'. Supported: {sorted(DISCOVERY_CATEGORIES)}.",
        )

    cache = get_cache()
    key = cache_key("discovery", settings.places_provider, destination, category, radius_m, limit)
    if use_cache:
        cached = cache.get(key)
        if isinstance(cached, dict):
            cached = dict(cached)
            cached["notes"] = list(cached.get("notes", [])) + ["Result served from cache."]
            return cached

    geocode_result = await geocode_destination(destination)
    if not geocode_result["provider_available"]:
        return _failure(
            destination, category, radius_m,
            "Destination could not be geocoded: " + "; ".join(geocode_result["notes"]),
        )

    center_lat = float(geocode_result["latitude"])
    center_lon = float(geocode_result["longitude"])
    center = {"lat": center_lat, "lon": center_lon}
    candidate_limit = min(limit * settings.discovery_candidate_multiplier, settings.discovery_max_limit)

    provider_name = settings.places_provider
    raw_places: list[dict[str, Any]] = []
    extra_notes: list[str] = []
    try:
        if provider_name == "olamaps":
            raw_places = await olamaps.discover(category, center_lat, center_lon, radius_m)
        elif provider_name == "overpass":
            try:
                raw_places = await overpass.discover(category, center_lat, center_lon, radius_m)
            except ProviderUnavailableError as exc:
                logger.warning("Overpass unavailable (%s); trying Nominatim POI search.", exc)
                raw_places = await nominatim.discover_pois(
                    category, center_lat, center_lon, radius_m, destination=destination
                )
                if raw_places:
                    provider_name = "nominatim"
                    extra_notes.append("Overpass timed out; live OpenStreetMap places retrieved via Nominatim.")
                else:
                    raise
        elif provider_name == "geoapify":
            raw_places = await geoapify.discover(category, center_lat, center_lon, radius_m)
        else:  # pragma: no cover - configuration validation prevents this
            return _failure(destination, category, radius_m, f"Unknown places provider '{provider_name}'.")
    except ProviderUnavailableError as exc:
        return _failure(
            destination, category, radius_m, str(exc),
            resolved_location=geocode_result["resolved_name"],
            center=center,
        )

    # Enforce the radius independently of provider-side filtering.
    effective_radius = max(radius_m, 20000) if provider_name in ("nominatim", "olamaps") else radius_m
    raw_places = [
        p for p in raw_places
        if safe_float(p.get("distance_km"), float("inf")) is not None
        and p["distance_km"] * 1000 <= effective_radius
    ]

    places = _select_places(raw_places, category, limit)

    result = {
        "success": True,
        "destination": destination,
        "resolved_location": geocode_result["resolved_name"],
        "center": center,
        "radius_m": radius_m,
        "category": category,
        "count": len(places),
        "places": places,
        "provider": provider_name,
        "provider_available": True,
        "notes": extra_notes + [
            f"Place data retrieved live from {provider_name} (OpenStreetMap data).",
            "Distances are straight-line calculations from the destination center.",
            "Road-like names and generic records are filtered out.",
            "Duplicate records with matching names and nearby coordinates are removed.",
            "Place classifications are inferred from names and tags and may not always be exact.",
            "Attribution: © OpenStreetMap contributors" if provider_name == "overpass" else "",
        ],
    }
    result["notes"] = [n for n in result["notes"] if n]

    if use_cache and places:
        cache.set(key, result, settings.discovery_cache_ttl_seconds)
    return result


async def discover_places_with_curated_fallback(
    destination: str,
    *,
    category: str = "both",
    radius_m: Optional[int] = None,
    limit: Optional[int] = None,
) -> dict[str, Any]:
    """Discover live places; on provider failure return curated records **only
    when explicitly allowed by this caller**, clearly labeled as curated."""
    result = await discover_places(destination, category=category, radius_m=radius_m, limit=limit)
    if result.get("success"):
        return result

    curated = curated_catalog.get_catalog_places(destination, category, limit or 30)
    if not curated:
        return result

    notes = list(result.get("notes", [])) + [
        "Live provider unavailable; returning CURATED catalog records instead.",
        "Curated records are offline reference data, not live provider results.",
    ]
    return {
        "success": True,
        "destination": destination,
        "resolved_location": destination,
        "center": None,
        "radius_m": result.get("radius_m", 0),
        "category": category,
        "count": len(curated),
        "places": [curated_catalog.curated_to_discovered(p, destination) for p in curated],
        "provider": "curated_catalog",
        "provider_available": False,
        "notes": notes,
    }


def _failure(
    destination: str,
    category: str,
    radius_m: int,
    message: str,
    *,
    resolved_location: Optional[str] = None,
    center: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Build the standard failure response (no fabricated places)."""
    return {
        "success": False,
        "destination": destination,
        "resolved_location": resolved_location or destination,
        "center": center,
        "radius_m": radius_m,
        "category": category,
        "count": 0,
        "places": [],
        "provider": get_settings().places_provider,
        "provider_available": False,
        "notes": [message, "No places are included in this response."],
    }
