"""Normalized place and discovery schemas.

Optional provider fields stay optional. ``verification_status`` states where
the data came from so clients can distinguish live provider results from
cached or curated records.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class PlaceOut(UuidCoercionMixin):
    """Normalized place record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    provider_place_id: str
    name: str
    category: str
    subcategory: Optional[str] = None
    latitude: float
    longitude: float
    address: Optional[str] = None
    locality: Optional[str] = None
    description: Optional[str] = None
    opening_hours: Optional[dict] = None
    website: Optional[str] = None
    phone: Optional[str] = None
    image_refs: Optional[list] = None
    source_attribution: str
    data_completeness: float
    verification_status: str
    retrieved_at: datetime
    extra: Optional[dict] = None


class DiscoveredPlaceOut(BaseModel):
    """A place returned live from discovery, with optional derived context."""

    place_id: Optional[str] = None
    provider: str
    provider_place_id: str
    name: str
    category: str
    subcategory: Optional[str] = None
    latitude: float
    longitude: float
    address: Optional[str] = None
    locality: Optional[str] = None
    description: Optional[str] = None
    opening_hours: Optional[dict] = None
    website: Optional[str] = None
    phone: Optional[str] = None
    image_refs: Optional[list] = None
    source_attribution: str
    data_completeness: float = 0.0
    verification_status: str = "provider_live"
    attraction_type: Optional[str] = None
    distance_km: Optional[float] = None
    estimated_cost_hint: Optional[float] = None
    accessibility: Optional[dict] = None


class DiscoveryResponse(BaseModel):
    """Discovery outcome with explicit provider availability."""

    success: bool
    destination: str
    resolved_location: Optional[str] = None
    center: Optional[dict] = None
    radius_m: int
    category: str
    count: int = 0
    places: list[DiscoveredPlaceOut] = Field(default_factory=list)
    provider: Optional[str] = None
    provider_available: bool = False
    notes: list[str] = Field(default_factory=list)


class GeocodeResponse(BaseModel):
    """Destination geocoding outcome."""

    query: str
    resolved_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    provider: Optional[str] = None
    provider_available: bool = False
    alternatives: list[dict] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class PlaceSearchRequest(BaseModel):
    """Programmatic place-search parameters."""

    destination: str = Field(min_length=1, max_length=150)
    category: str = Field(default="both")
    radius_m: int = Field(default=7000, ge=100, le=50000)
    limit: int = Field(default=30, ge=1, le=50)
    interests: list[str] = Field(default_factory=list)


class CuratedPlaceOut(DiscoveredPlaceOut):
    """A curated catalog record, always labeled as curated."""

    verification_status: str = "curated"
    best_time_to_visit: Optional[str] = None
    highlights: Optional[list[str]] = None
    rating: Optional[float] = None
