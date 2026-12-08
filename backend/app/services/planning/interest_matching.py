"""Interest-to-place keyword matching (deterministic, not semantic AI).

Ported from the reference planner: restaurants match the Food interest only,
and all other interests use curated keyword sets against place text.
"""

from __future__ import annotations

from typing import Any

INTEREST_KEYWORDS: dict[str, tuple[str, ...]] = {
    "history": (
        "historic", "history", "museum", "monument", "heritage", "castle",
        "fort", "temple", "palace", "archaeological", "memorial", "mausoleum",
        "haveli", "citadel", "arts_centre", "theatre",
    ),
    "nature": (
        "park", "garden", "nature", "viewpoint", "lake", "waterfall", "forest",
        "beach", "sanctuary", "riverfront", "botanical", "nature_reserve", "wood",
    ),
    "adventure": (
        "adventure", "theme park", "theme_park", "zoo", "outdoor", "amusement",
        "recreation", "water park", "water_park", "aquarium", "sports",
    ),
    "food": ("restaurant", "cafe", "food", "cuisine", "bistro", "eatery", "fast_food"),
    "shopping": ("market", "mall", "shopping", "bazaar", "craft", "souvenir", "marketplace", "department_store"),
    "relaxation": ("park", "garden", "spa", "lake", "beach", "viewpoint", "nature reserve", "botanical", "wellness"),
}


def matches_interest(place: dict[str, Any], interest: str) -> bool:
    """Check whether a discovered place matches an interest (keyword-based)."""
    interest_key = str(interest).strip().casefold()
    category = str(place.get("category") or "").casefold()

    if interest_key == "food":
        return category in ("restaurant", "cafe") or "restaurant" in str(place.get("subcategory") or "")

    if category == "restaurant" and interest_key != "food":
        # Restaurants are excluded from all non-food interests except when the
        # record is actually a cafe-like venue categorized as food.
        return False

    keywords = INTEREST_KEYWORDS.get(interest_key)
    if not keywords:
        return False

    text = " ".join(
        str(place.get(key) or "")
        for key in ("name", "category", "subcategory", "place_type", "cuisine", "categories", "description")
    ).casefold().replace("_", " ").replace(".", " ")

    return any(keyword in text for keyword in keywords)


def interest_matches_any(place: dict[str, Any], interests: list[str]) -> bool:
    """Return True when the place matches at least one interest."""
    return any(matches_interest(place, interest) for interest in interests)
