"""Normalized place record model (provider cache shared across users)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class PlaceVerificationStatus(str, enum.Enum):
    """Provenance quality of a stored place record."""

    PROVIDER_LIVE = "provider_live"        # fetched from an external provider
    CACHED = "cached"                      # persisted earlier from a provider
    CURATED = "curated"                    # from the offline curated catalog
    UNVERIFIED = "unverified"


class Place(TimestampMixin, Base):
    """A discovered point of interest normalized from a provider response.

    Places form a shared discovery cache. Records never invent data: optional
    fields remain ``None`` when the provider did not supply them, and
    ``verification_status`` states where the data came from.
    """

    __tablename__ = "places"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_place_id: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    subcategory: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    locality: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(nullable=True)
    opening_hours: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    image_refs: Mapped[Optional[list]] = mapped_column(JSONVariant, nullable=True)
    source_attribution: Mapped[str] = mapped_column(String(120), nullable=False)
    data_completeness: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(20), default=PlaceVerificationStatus.PROVIDER_LIVE.value, nullable=False
    )
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    extra: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)

    activities: Mapped[list["ItineraryActivity"]] = relationship(  # noqa: F821
        "ItineraryActivity", back_populates="place"
    )

    __table_args__ = (
        UniqueConstraint("provider", "provider_place_id", name="uq_places_provider_id"),
        Index("ix_places_lat_lon", "latitude", "longitude"),
        Index("ix_places_name", "name"),
    )
