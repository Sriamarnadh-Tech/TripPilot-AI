"""Weather endpoints (live Open-Meteo data with explicit availability)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser
from app.services.weather.service import get_weather

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("")
async def weather(
    user: CurrentUser,
    destination: str = Query(min_length=1, max_length=150),
    forecast_days: int = Query(default=3, ge=1, le=7),
) -> dict:
    """Current weather and daily forecast for a destination.

    Live Open-Meteo data. When the provider is unreachable the response
    reports ``available=false`` with notes — fabricated weather is never
    returned.
    """
    return await get_weather(destination, forecast_days=forecast_days)
