"""Routing endpoints: distances and travel durations with provenance."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser
from app.services.routing.service import get_route

router = APIRouter(prefix="/routes", tags=["routes"])


@router.get("")
async def route(
    user: CurrentUser,
    origin: str = Query(min_length=1, max_length=150),
    destination: str = Query(min_length=1, max_length=150),
    profile: str = Query(default="driving"),
) -> dict:
    """Compute distance and travel duration between two named places.

    Real OSRM routing when reachable; otherwise a clearly-labeled haversine
    approximation (``approximate=true`` with an explanatory note).
    """
    return await get_route(origin=origin, destination=destination, profile=profile)
