"""Place ranking, duplicate detection, and diversified selection.

Ported from the reference implementation with identical guarantees: closer
places are not automatically better than generic records, duplicate-name
records at nearly identical coordinates are merged, and diversity is a
preference rather than a reason to return fewer results.
"""

from __future__ import annotations

from typing import Any, Optional

from app.core.config import get_settings
from app.integrations.places.normalization import (
    haversine_km,
    normalize_name_for_matching,
    safe_float,
)


def place_quality_score(place: dict[str, Any]) -> tuple[int, int, float, str]:
    """Sort key: category relevance, metadata completeness, distance, name."""
    categories = {str(c).casefold() for c in place.get("categories", []) or []}
    name = str(place.get("name", "")).strip()
    normalized_name = normalize_name_for_matching(name)

    if place.get("category") == "attraction":
        if any(c.startswith("tourism.attraction") for c in categories) or place.get("provider") in ("openstreetmap", "olamaps"):
            category_rank = 0
        elif any(c.startswith("entertainment.museum") for c in categories):
            category_rank = 1
        else:
            category_rank = 2
    else:
        if any(c.startswith("catering.restaurant") for c in categories):
            category_rank = 0
        elif any(c.startswith("catering.cafe") for c in categories):
            category_rank = 1
        else:
            category_rank = 2

    generic_rank = 1 if normalized_name in {"", "unknown"} else 0
    metadata_count = sum(
        bool(place.get(field))
        for field in ("address", "website", "phone", "opening_hours", "description", "image_refs")
    )
    distance = safe_float(place.get("distance_km"), float("inf")) or float("inf")
    completeness = safe_float(place.get("data_completeness"), 0.0) or 0.0

    # Higher completeness reduces the rank (better placement).
    return (
        category_rank * 10 + generic_rank,
        -(metadata_count + int(completeness * 5)),
        distance,
        normalized_name,
    )


def rank_places(places: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return places ordered from best to least preferred (stable)."""
    return sorted(places, key=place_quality_score)


def deduplicate_places(places: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate IDs and same-name records at nearly identical coordinates."""
    settings = get_settings()
    threshold_km = settings.discovery_duplicate_distance_km
    ranked = rank_places(places)
    unique: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for place in ranked:
        pid = str(place.get("provider_place_id", "")).strip()
        if pid and pid in seen_ids:
            continue
        name_key = normalize_name_for_matching(place.get("name", ""))
        lat = safe_float(place.get("latitude"))
        lon = safe_float(place.get("longitude"))

        duplicate = False
        for existing in unique:
            if place.get("category") != existing.get("category"):
                continue
            if not name_key or name_key != normalize_name_for_matching(existing.get("name", "")):
                continue
            e_lat = safe_float(existing.get("latitude"))
            e_lon = safe_float(existing.get("longitude"))
            if lat is None or lon is None or e_lat is None or e_lon is None:
                continue
            if haversine_km(lat, lon, e_lat, e_lon) <= threshold_km:
                duplicate = True
                break

        if duplicate:
            continue
        if pid:
            seen_ids.add(pid)
        unique.append(place)

    return unique


def select_diverse_attractions(places: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Select attractions avoiding repetitive attraction types (3 passes)."""
    settings = get_settings()
    max_same_type = settings.discovery_max_same_attraction_type
    if limit <= 0 or not places:
        return []

    ranked = rank_places(deduplicate_places(places))
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    type_counts: dict[str, int] = {}

    def place_type(place: dict[str, Any]) -> str:
        return str(place.get("subcategory") or place.get("attraction_type") or "other")

    # Pass 1: one place per attraction type.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        ptype = place_type(place)
        if type_counts.get(ptype, 0) >= 1:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)
        type_counts[ptype] = type_counts.get(ptype, 0) + 1

    # Pass 2: allow up to max_same_type of each type.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        ptype = place_type(place)
        if type_counts.get(ptype, 0) >= max_same_type:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)
        type_counts[ptype] = type_counts.get(ptype, 0) + 1

    # Pass 3: fill remaining slots regardless of type when candidates are scarce.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)

    return selected[:limit]


def select_diverse_restaurants(places: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Select restaurants preferring varied cuisine metadata (3 passes)."""
    settings = get_settings()
    max_same_cuisine = settings.discovery_max_same_cuisine
    if limit <= 0 or not places:
        return []

    ranked = rank_places(deduplicate_places(places))
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    cuisine_counts: dict[str, int] = {}

    def cuisine_type(place: dict[str, Any]) -> str:
        cuisine = str(place.get("cuisine") or "").strip().casefold()
        return cuisine if cuisine else "unknown"

    # Pass 1: prefer distinct cuisine groups.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        ctype = cuisine_type(place)
        if ctype == "unknown":
            continue
        if cuisine_counts.get(ctype, 0) >= 1:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)
        cuisine_counts[ctype] = cuisine_counts.get(ctype, 0) + 1

    # Pass 2: allow repeats up to max_same_cuisine; admit unknown-cuisine records.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        ctype = cuisine_type(place)
        if ctype != "unknown" and cuisine_counts.get(ctype, 0) >= max_same_cuisine:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)
        if ctype != "unknown":
            cuisine_counts[ctype] = cuisine_counts.get(ctype, 0) + 1

    # Pass 3: fill remaining slots.
    for place in ranked:
        if len(selected) >= limit:
            break
        pid = str(place.get("provider_place_id", ""))
        if pid and pid in selected_ids:
            continue
        selected.append(place)
        if pid:
            selected_ids.add(pid)

    return selected[:limit]


def balance_categories(
    attractions: list[dict[str, Any]],
    restaurants: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Balance attractions and restaurants for the combined category."""
    if limit <= 0:
        return []

    ranked_attractions = rank_places(deduplicate_places(attractions))
    ranked_restaurants = rank_places(deduplicate_places(restaurants))

    attraction_target = (limit + 1) // 2
    restaurant_target = limit // 2

    selected = (
        select_diverse_attractions(ranked_attractions, attraction_target)
        + select_diverse_restaurants(ranked_restaurants, restaurant_target)
    )
    selected_ids = {
        str(p.get("provider_place_id", ""))
        for p in selected
        if p.get("provider_place_id")
    }

    remaining_attractions = [
        p for p in ranked_attractions if str(p.get("provider_place_id", "")) not in selected_ids
    ]
    remaining_restaurants = [
        p for p in ranked_restaurants if str(p.get("provider_place_id", "")) not in selected_ids
    ]

    while len(selected) < limit:
        slots = limit - len(selected)
        if not remaining_attractions and not remaining_restaurants:
            break
        attraction_count = sum(p.get("category") == "attraction" for p in selected)
        restaurant_count = sum(p.get("category") == "restaurant" for p in selected)
        if remaining_attractions and (
            not remaining_restaurants or attraction_count <= restaurant_count
        ):
            batch = select_diverse_attractions(remaining_attractions, min(slots, len(remaining_attractions)))
        else:
            batch = select_diverse_restaurants(remaining_restaurants, min(slots, len(remaining_restaurants)))
        if not batch:
            break
        for place in batch:
            pid = str(place.get("provider_place_id", ""))
            if pid and pid in selected_ids:
                continue
            selected.append(place)
            if pid:
                selected_ids.add(pid)
            if len(selected) >= limit:
                break
        remaining_attractions = [
            p for p in remaining_attractions if str(p.get("provider_place_id", "")) not in selected_ids
        ]
        remaining_restaurants = [
            p for p in remaining_restaurants if str(p.get("provider_place_id", "")) not in selected_ids
        ]

    selected.sort(
        key=lambda p: (
            safe_float(p.get("distance_km"), float("inf")) or float("inf"),
            normalize_name_for_matching(p.get("name", "")),
        )
    )
    return selected[:limit]


def rank_by_interest(
    places: list[dict[str, Any]],
    interests: list[str],
) -> list[dict[str, Any]]:
    """Re-rank places so interest-matching records come first per interest."""
    from app.services.planning.interest_matching import matches_interest

    result: list[tuple[int, int, float, str, dict[str, Any]]] = []
    for idx, place in enumerate(places):
        matched_index = None
        for i, interest in enumerate(interests):
            if matches_interest(place, interest):
                matched_index = i
                break
        distance = safe_float(place.get("distance_km"), 99.0) or 99.0
        result.append(
            (
                0 if matched_index is not None else 1,
                matched_index if matched_index is not None else 999,
                distance,
                str(idx),
                place,
            )
        )
    result.sort(key=lambda item: item[:4])
    return [item[4] for item in result]
