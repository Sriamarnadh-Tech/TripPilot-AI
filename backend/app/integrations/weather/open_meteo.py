"""Open-Meteo geocoding and forecast adapter (free, no API key required)."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError
from app.integrations.http import request_with_retries
from app.integrations.places.normalization import safe_float

logger = logging.getLogger(__name__)


async def geocode(query: str, *, count: int = 5) -> list[dict[str, Any]]:
    """Geocode a destination via the Open-Meteo geocoding API."""
    settings = get_settings()
    response = await request_with_retries(
        "GET",
        settings.open_meteo_geocoding_url,
        provider_key="open_meteo",
        rate_limit_seconds=settings.open_meteo_rate_limit_seconds,
        params={"name": query, "count": max(1, min(count, 10)), "language": "en", "format": "json"},
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("open_meteo", "Open-Meteo geocoding returned invalid JSON.") from exc

    results = data.get("results") or []
    out: list[dict[str, Any]] = []
    for item in results:
        lat = safe_float(item.get("latitude"))
        lon = safe_float(item.get("longitude"))
        if lat is None or lon is None:
            continue
        parts = [item.get("name"), item.get("admin1"), item.get("country")]
        resolved = ", ".join(str(p) for p in parts if p)
        out.append(
            {
                "name": str(item.get("name") or query),
                "latitude": lat,
                "longitude": lon,
                "display_name": resolved,
                "locality": item.get("admin1"),
                "provider": "open_meteo",
            }
        )
    return out


async def get_forecast(
    latitude: float,
    longitude: float,
    *,
    forecast_days: int = 3,
) -> dict[str, Any]:
    """Fetch current weather plus a daily forecast for a coordinate.

    Returns live provider data. Raises ProviderUnavailableError when the
    service cannot be reached — callers must never fabricate weather values.
    """
    settings = get_settings()
    response = await request_with_retries(
        "GET",
        settings.open_meteo_forecast_url,
        provider_key="open_meteo",
        rate_limit_seconds=settings.open_meteo_rate_limit_seconds,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "forecast_days": max(1, min(forecast_days, 7)),
            "timezone": "auto",
        },
    )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("open_meteo", "Open-Meteo forecast returned invalid JSON.") from exc

    return {
        "current": data.get("current") or {},
        "daily": data.get("daily") or {},
        "timezone": data.get("timezone"),
    }


def precipitation_probability_on(daily: dict[str, Any], target: date) -> Optional[float]:
    """Extract the max precipitation probability for a date from a daily payload."""
    dates = daily.get("time") or []
    if isinstance(dates, list):
        for idx, value in enumerate(dates):
            if str(value) == target.isoformat():
                probs = daily.get("precipitation_probability_max") or []
                if idx < len(probs):
                    return safe_float(probs[idx])
    return None


def weather_code_description(code: Optional[float]) -> Optional[str]:
    """Return a human-readable WMO weather-code description."""
    mapping = {
        0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
        45: "Fog", 48: "Depositing rime fog",
        51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
        61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
        71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
        80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
        95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
    }
    if code is None:
        return None
    return mapping.get(int(code))
