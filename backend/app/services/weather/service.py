"""Weather service: current conditions and multi-day forecasts.

Open-Meteo is the configured provider. When the provider is unavailable the
service reports explicit availability information; it never invents weather
values (the fabricated fallback of the reference implementation was removed).
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.cache import cache_key, get_cache
from app.integrations.weather import open_meteo
from app.services.discovery.service import geocode_destination

logger = logging.getLogger(__name__)


async def get_weather(
    destination: str,
    *,
    forecast_days: int = 3,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> dict[str, Any]:
    """Return live current weather and daily forecast for a destination.

    Returns:
        ``{"destination", "resolved", "latitude", "longitude",
        "available", "current_weather", "daily_forecast", "units",
        "source", "notes"}`` — when unavailable, ``available=False`` and no
        fabricated measurements are included.
    """
    settings = get_settings()
    notes: list[str] = []
    resolved_name: Optional[str] = destination

    if latitude is None or longitude is None:
        geo = await geocode_destination(destination)
        if not geo["provider_available"]:
            return {
                "destination": destination,
                "resolved": None,
                "latitude": None,
                "longitude": None,
                "available": False,
                "current_weather": None,
                "daily_forecast": None,
                "units": None,
                "source": None,
                "notes": geo["notes"] + ["Weather unavailable: destination could not be geocoded."],
            }
        latitude = float(geo["latitude"])
        longitude = float(geo["longitude"])
        resolved_name = geo["resolved_name"]

    cache = get_cache()
    key = cache_key("weather", latitude, longitude, forecast_days)
    if settings.weather_cache_ttl_seconds > 0:
        cached = cache.get(key)
        if isinstance(cached, dict):
            cached = dict(cached)
            cached["notes"] = list(cached.get("notes", [])) + ["Result served from cache."]
            return cached

    try:
        forecast = await open_meteo.get_forecast(latitude, longitude, forecast_days=forecast_days)
    except ProviderUnavailableError as exc:
        return {
            "destination": destination,
            "resolved": resolved_name,
            "latitude": latitude,
            "longitude": longitude,
            "available": False,
            "current_weather": None,
            "daily_forecast": None,
            "units": None,
            "source": None,
            "notes": [f"Weather provider unavailable: {exc}"],
        }

    result = {
        "destination": destination,
        "resolved": resolved_name,
        "latitude": latitude,
        "longitude": longitude,
        "available": True,
        "current_weather": forecast["current"],
        "daily_forecast": forecast["daily"],
        "units": {"temperature": "°C", "wind_speed": "km/h", "precipitation": "mm"},
        "source": "Open-Meteo live API",
        "notes": notes,
    }
    if settings.weather_cache_ttl_seconds > 0:
        cache.set(key, result, settings.weather_cache_ttl_seconds)
    return result


def precipitation_probability_for_date(daily: dict[str, Any], target: date) -> Optional[float]:
    """Max precipitation probability (%) on a date, or None when unknown."""
    return open_meteo.precipitation_probability_on(daily, target)


def is_severe_weather_expected(daily: dict[str, Any], target: date) -> bool:
    """Heuristic: heavy precipitation probability or storm codes on a date."""
    probability = precipitation_probability_for_date(daily, target)
    codes = daily.get("weather_code") or []
    dates = daily.get("time") or []
    code: Optional[float] = None
    if isinstance(dates, list) and target.isoformat() in [str(d) for d in dates]:
        idx = [str(d) for d in dates].index(target.isoformat())
        if idx < len(codes):
            try:
                code = float(codes[idx])
            except (TypeError, ValueError):
                code = None
    stormy = code is not None and code in (95.0, 96.0, 99.0, 65.0, 75.0, 82.0)
    heavy_rain = probability is not None and probability >= 70.0
    return bool(stormy or heavy_rain)


def forecast_dates(daily: dict[str, Any]) -> list[date]:
    """Parse the daily forecast date list."""
    dates: list[date] = []
    for raw in daily.get("time") or []:
        try:
            dates.append(date.fromisoformat(str(raw)))
        except ValueError:
            continue
    return dates
