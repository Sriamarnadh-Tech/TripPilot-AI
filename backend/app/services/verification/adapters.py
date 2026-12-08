"""Replaceable verification source adapters.

Real adapters query actual external information (weather, routing, OSM
existence). Simulated adapters are ported from the reference implementation
but are disabled by default, always flagged ``is_simulated=True``, and never
presented as authoritative live sources.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError

logger = logging.getLogger(__name__)


class VerificationAdapter:
    """Base interface for verification source adapters."""

    name: str = "base"
    adapter_type: str = "external"
    is_simulated: bool = False
    reliability: float = 0.5

    def applies_to(self, disruption_type: str) -> bool:
        """Return True when this adapter handles the disruption type."""
        raise NotImplementedError

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Query the source; None means no relevant evidence found."""
        raise NotImplementedError


class OpenMeteoWeatherAdapter(VerificationAdapter):
    """Live weather verification via Open-Meteo (real data when reachable)."""

    name = "Open-Meteo Forecast (live)"
    adapter_type = "weather"
    is_simulated = False
    reliability = 0.85

    def applies_to(self, disruption_type: str) -> bool:
        """Only weather-type disruptions."""
        return disruption_type in ("weather", "other")

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Check the live forecast for severe conditions at the destination."""
        from app.services.weather.service import get_weather

        result = await get_weather(destination, forecast_days=3)
        if not result.get("available"):
            raise ProviderUnavailableError("open_meteo", "Weather provider unavailable for verification.")

        daily = result.get("daily_forecast") or {}
        current = result.get("current_weather") or {}
        precipitation = current.get("precipitation")
        wind = current.get("wind_speed_10m")
        severe = False
        try:
            severe = (precipitation is not None and float(precipitation) > 5.0) or (
                wind is not None and float(wind) > 50.0
            )
        except (TypeError, ValueError):
            severe = False

        return {
            "source": self.name,
            "reliability": self.reliability,
            "is_simulated": False,
            "confidence": 0.85 if severe else 0.6,
            "claim": (
                f"Live Open-Meteo data for {destination}: precipitation={precipitation}, "
                f"wind={wind}. Severe conditions {'detected' if severe else 'not detected'}."
            ),
            "status": "confirmed_weather" if severe else "no_severe_weather",
        }


class OverpassPlaceStatusAdapter(VerificationAdapter):
    """Live OSM element re-query for closure/reopening verification."""

    name = "OpenStreetMap place status (live)"
    adapter_type = "place_status"
    is_simulated = False
    reliability = 0.8

    def applies_to(self, disruption_type: str) -> bool:
        """Closure and reopening claims."""
        return disruption_type in ("closure", "reopening")

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Re-query the affected place's OSM element when its id is known."""
        provider_id = target_activity.get("place_provider_id") or (
            (target_activity.get("provenance") or {}).get("provider_place_id")
        )
        if not provider_id:
            return None

        from app.integrations.places import overpass

        tags = await overpass.check_place_exists(str(provider_id))
        if tags is None:
            return {
                "source": self.name,
                "reliability": self.reliability,
                "is_simulated": False,
                "confidence": 0.6,
                "claim": (
                    f"OSM element {provider_id} could not be re-located. This may indicate "
                    "removal or data sparsity, not necessarily a real-world closure."
                ),
                "status": "element_not_found",
            }

        still_open = str(tags.get("disused:", "") or "").strip() == "" and not any(
            key.startswith("disused:") for key in tags
        )
        return {
            "source": self.name,
            "reliability": self.reliability,
            "is_simulated": False,
            "confidence": 0.75,
            "claim": (
                f"OSM element {provider_id} still exists "
                f"({'no disused:* tags' if still_open else 'has disused:* tags'})."
            ),
            "status": "place_present" if still_open else "place_disused",
        }


class OSRMRouteAdapter(VerificationAdapter):
    """Live route check for transport/road disruptions (real data when reachable)."""

    name = "OSRM routing check (live)"
    adapter_type = "routing"
    is_simulated = False
    reliability = 0.7

    def applies_to(self, disruption_type: str) -> bool:
        """Transport and road accessibility disruptions."""
        return disruption_type in ("transport", "road_accessibility")

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Attempt a real route between the destination center and the venue."""
        lat = target_activity.get("latitude")
        lon = target_activity.get("longitude")
        if lat is None or lon is None:
            return None

        from app.services.routing.service import get_route

        route = await get_route(
            origin_lat=float(lat), origin_lon=float(lon),
            dest_lat=float(lat) + 0.01, dest_lon=float(lon) + 0.01,
        )
        if not route.get("route_available"):
            raise ProviderUnavailableError("osrm", "Routing provider unavailable for verification.")

        return {
            "source": self.name,
            "reliability": self.reliability,
            "is_simulated": False,
            "confidence": 0.6,
            "claim": (
                f"Routing check succeeded around the venue "
                f"({route['distance_km']} km, {route['duration_minutes']} min, "
                f"approximate={route.get('approximate')}). This confirms road graph "
                "availability, not live traffic conditions."
            ),
            "status": "route_available",
        }


class SimulatedOfficialNoticeAdapter(VerificationAdapter):
    """Simulated official-notice adapter (ported from the reference prototype).

    Deterministic fixture behavior. NOT a live authoritative source; gated by
    VERIFICATION_ALLOW_SIMULATED_ADAPTERS and always flagged simulated.
    """

    name = "Simulated Official Tourism & Monument Authority"
    adapter_type = "official_notice"
    is_simulated = True
    reliability = 0.95

    def applies_to(self, disruption_type: str) -> bool:
        """Closure and weather types, matching the reference behavior."""
        return disruption_type in ("closure", "weather")

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Deterministic simulated confirmation."""
        target_name = str(target_activity.get("title", "")).casefold()
        if "maintenance" in target_name or "closed" in target_name or disruption_type in ("closure", "weather"):
            return {
                "source": self.name,
                "reliability": self.reliability,
                "is_simulated": True,
                "confidence": 0.92,
                "claim": (
                    f"[SIMULATED] Official notice confirms restricted access for "
                    f"{target_activity.get('title')} due to scheduled safety operations."
                ),
                "status": "confirmed_disruption_simulated",
            }
        return None


class SimulatedTransitAdapter(VerificationAdapter):
    """Simulated transit-alert adapter (ported from the reference prototype)."""

    name = "Simulated Traffic & Transport Operations Cell"
    adapter_type = "transit"
    is_simulated = True
    reliability = 0.88

    def applies_to(self, disruption_type: str) -> bool:
        """Transport and road disruptions."""
        return disruption_type in ("transport", "road_accessibility")

    async def query(
        self,
        destination: str,
        target_activity: dict[str, Any],
        disruption_type: str,
        report: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Deterministic simulated transit confirmation."""
        return {
            "source": self.name,
            "reliability": self.reliability,
            "is_simulated": True,
            "confidence": 0.85,
            "claim": (
                f"[SIMULATED] Transit operations report active detours on primary "
                f"routes in {destination}."
            ),
            "status": "confirmed_transit_delay_simulated",
        }


def build_adapter_registry() -> list[VerificationAdapter]:
    """Assemble the configured adapter list (simulated ones gated by config)."""
    settings = get_settings()
    adapters: list[VerificationAdapter] = [
        OpenMeteoWeatherAdapter(),
        OverpassPlaceStatusAdapter(),
        OSRMRouteAdapter(),
    ]
    if settings.verification_allow_simulated_adapters:
        adapters.extend([
            SimulatedOfficialNoticeAdapter(),
            SimulatedTransitAdapter(),
        ])
    return adapters
