"""Shared normalization helpers for provider place records.

Providers return heterogeneous payloads; every adapter funnels its raw
results through these helpers so downstream consumers see a consistent,
honest representation. Nothing here fabricates values: optional fields stay
absent when the provider did not supply them.
"""

from __future__ import annotations

import math
import re
from typing import Any, Optional

INVALID_NAME_PATTERN = re.compile(
    r"""
    \b(
        road|street|highway|expressway|lane|bylane|
        flyover|underpass|overpass|intersection|junction|
        roundabout|service\s+road|main\s+road|
        bus\s+stop|railway\s+line|platform
    )\b
    """,
    re.IGNORECASE | re.VERBOSE,
)

GENERIC_NAMES = frozenset(
    {
        "",
        "unnamed place",
        "unknown",
        "unknown place",
        "yes",
        "no",
        "restaurant",
        "cafe",
        "attraction",
        "building",
    }
)

# Heuristic attraction-type keywords (not authoritative provider labels).
ATTRACTION_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "museum": ("museum", "gallery", "exhibition"),
    "historical": (
        "fort", "palace", "monument", "historic", "heritage", "archaeological",
        "archaeology", "mausoleum", "memorial", "observatory", "haveli",
        "citadel", "castle",
    ),
    "religious": (
        "temple", "mosque", "church", "shrine", "gurudwara", "gurdwara",
        "monastery", "mandir", "dargah", "cathedral", "stupa",
    ),
    "nature": (
        "park", "garden", "lake", "waterfall", "nature reserve", "national park",
        "zoo", "botanical", "sanctuary", "forest", "riverfront",
    ),
    "viewpoint": ("viewpoint", "observation tower", "lookout", "scenic", "sunset point", "watchtower", "panorama"),
    "cultural": ("cultural", "theatre", "theater", "arts centre", "arts center", "craft", "performance"),
    "entertainment": ("amusement", "theme park", "water park", "aquarium", "entertainment", "recreation"),
}


def safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    """Convert a value to a finite float without raising."""
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if math.isfinite(result) else default


def normalize_name_for_matching(name: Any) -> str:
    """Normalize text for matching and duplicate detection (diacritics stripped)."""
    if not name:
        return ""
    import unicodedata

    normalized = str(name).casefold().replace("&", " and ")
    normalized = unicodedata.normalize("NFKD", normalized)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
    return " ".join(normalized.split())


def is_valid_place_name(name: Any) -> bool:
    """Reject generic labels and road-related records."""
    cleaned = " ".join(str(name or "").split())
    normalized = cleaned.casefold().strip(" .,;:-")
    if normalized in GENERIC_NAMES:
        return False
    if len(cleaned) < 2:
        return False
    return not INVALID_NAME_PATTERN.search(cleaned)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres (rounded to metres)."""
    earth_radius_km = 6371.0
    lat1_rad, lat2_rad = math.radians(lat1), math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2
    )
    a = min(1.0, max(0.0, a))
    return round(earth_radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def detect_attraction_type(name: str, subcategory: Optional[str], extra_categories: Optional[list[str]]) -> str:
    """Infer an attraction type from name and category text.

    The result is a heuristic classification, clearly distinct from
    provider-supplied categories.
    """
    text = " ".join(
        filter(
            None,
            [
                normalize_name_for_matching(name),
                normalize_name_for_matching(subcategory or ""),
                " ".join(normalize_name_for_matching(c) for c in (extra_categories or [])),
            ],
        )
    )
    for attraction_type, keywords in ATTRACTION_TYPE_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            return attraction_type
    return "other"


def detect_restaurant_type(cuisine: Optional[str]) -> str:
    """Infer a restaurant grouping from cuisine metadata (or 'unknown')."""
    if not cuisine:
        return "unknown"
    parts = re.split(r"[;,|/]+", str(cuisine))
    normalized = {normalize_name_for_matching(p) for p in parts if p.strip()}
    if not normalized:
        return "unknown"
    return "|".join(sorted(normalized))


def completeness_score(fields: dict[str, Any]) -> float:
    """Fraction of the optional metadata fields a provider populated.

    The field set is the normalized-place contract: address, locality,
    description, opening_hours, website, phone, image_refs, subcategory.
    """
    tracked = (
        "address",
        "locality",
        "description",
        "opening_hours",
        "website",
        "phone",
        "image_refs",
        "subcategory",
    )
    populated = sum(1 for key in tracked if fields.get(key))
    return round(populated / len(tracked), 3)
