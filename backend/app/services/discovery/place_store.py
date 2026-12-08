"""Place persistence: upsert discovered records into the shared cache table."""

from __future__ import annotations

import logging
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.place import Place, PlaceVerificationStatus

logger = logging.getLogger(__name__)


def upsert_discovered_places(
    session: Session,
    discovered: list[dict[str, Any]],
    *,
    provider_status: str = PlaceVerificationStatus.PROVIDER_LIVE.value,
) -> dict[str, UUID]:
    """Persist discovered place dicts and map provider ids to DB ids.

    Records keep their provenance (provider, attribution, retrieval time).
    Existing provider records are refreshed with non-null fields rather than
    duplicated. Returns ``{provider_place_id: place_db_id}``.
    """
    mapping: dict[str, UUID] = {}

    for place in discovered:
        provider = str(place.get("provider") or "unknown")
        provider_place_id = str(place.get("provider_place_id") or "").strip()
        if not provider_place_id:
            continue

        latitude = place.get("latitude")
        longitude = place.get("longitude")
        if latitude is None or longitude is None:
            continue

        status = place.get("verification_status") or provider_status
        row = session.scalar(
            select(Place).where(
                Place.provider == provider,
                Place.provider_place_id == provider_place_id,
            )
        )
        if row is None:
            row = Place(
                provider=provider,
                provider_place_id=provider_place_id,
                name=str(place.get("name") or "Unnamed"),
                category=str(place.get("category") or "attraction"),
                latitude=float(latitude),
                longitude=float(longitude),
                verification_status=status,
                source_attribution=str(place.get("source_attribution") or provider),
            )
            session.add(row)
        else:
            row.name = str(place.get("name") or row.name)
            row.category = str(place.get("category") or row.category)

        row.subcategory = place.get("subcategory")
        row.address = place.get("address")
        row.locality = place.get("locality")
        row.description = place.get("description")
        row.opening_hours = place.get("opening_hours")
        row.website = place.get("website")
        row.phone = place.get("phone")
        row.image_refs = place.get("image_refs")
        row.data_completeness = float(place.get("data_completeness") or 0.0)
        row.verification_status = status
        row.extra = {
            k: place[k]
            for k in ("cuisine", "accessibility", "estimated_cost_hint", "rating", "highlights",
                      "best_time_to_visit", "estimated_duration_minutes", "destination")
            if place.get(k) is not None
        } or None
        session.flush()

        mapping[provider_place_id] = row.id

    return mapping


def attach_place_ids(
    discovered: list[dict[str, Any]],
    mapping: dict[str, UUID],
) -> list[dict[str, Any]]:
    """Attach DB place ids onto discovered dicts (mutating copies)."""
    for place in discovered:
        pid = str(place.get("provider_place_id") or "")
        if pid and pid in mapping:
            place["place_id"] = str(mapping[pid])
    return discovered
