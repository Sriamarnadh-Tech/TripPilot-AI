"""Place discovery endpoints (live providers + labeled curated catalog)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser, SessionDep
from app.integrations.places import catalog as curated_catalog
from app.integrations.places.catalog import curated_to_discovered
from app.services.discovery.service import discover_places, geocode_destination

router = APIRouter(prefix="/places", tags=["places"])


@router.get("/discover")
async def discover(
    user: CurrentUser,
    session: SessionDep,
    destination: str = Query(min_length=1, max_length=150),
    category: str = Query(default="both"),
    radius_m: int = Query(default=7000, ge=100, le=50000),
    limit: int = Query(default=30, ge=1, le=50),
) -> dict:
    """Discover real places around a destination via the configured provider.

    Results carry full provenance. Provider failures are reported explicitly;
    no fabricated records are ever returned.
    """
    return await discover_places(
        destination, category=category, radius_m=radius_m, limit=limit
    )


@router.get("/curated")
def get_curated_catalog(
    user: CurrentUser,
    destination: str = Query(default="", max_length=150),
) -> dict:
    """Return the curated offline catalog, always labeled as curated data."""
    if destination:
        places = curated_catalog.get_catalog_places(destination, "both", 50)
        return {
            "success": True,
            "destination": destination,
            "data_source": "curated_catalog",
            "note": (
                "Curated offline reference data — NOT live provider results. "
                "Coordinates and costs are catalog estimates."
            ),
            "count": len(places),
            "places": [curated_to_discovered(p, destination) for p in places],
        }
    return {
        "success": True,
        "data_source": "curated_catalog",
        "destinations": list(curated_catalog.LOCAL_DESTINATIONS_CATALOG.keys()),
        "catalog": curated_catalog.LOCAL_DESTINATIONS_CATALOG,
    }


@router.get("/geocode")
async def geocode(
    user: CurrentUser,
    query: str = Query(min_length=1, max_length=150),
) -> dict:
    """Geocode a destination with explicit provider availability reporting."""
    return await geocode_destination(query)
