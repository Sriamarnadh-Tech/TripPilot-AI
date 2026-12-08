"""Trip CRUD with strict user ownership."""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError, ValidationError
from app.core.uuid_utils import parse_uuid
from app.models.trip import Trip, TripPreference, TripStatus, TravelStyle
from app.models.user import User
from app.schemas.trip import TripCreate, TripUpdate

logger = logging.getLogger(__name__)


def get_owned_trip(session: Session, trip_id: str, user: User) -> Trip:
    """Fetch a trip enforcing ownership; 404 on missing or foreign trips."""
    trip_uuid = parse_uuid(trip_id)
    if trip_uuid is not None:
        trip = session.get(Trip, trip_uuid)
    else:
        trip = None
    if trip is None or trip.user_id != user.id:
        raise NotFoundError("Trip not found.")
    return trip


def create_trip(session: Session, user: User, payload: TripCreate) -> Trip:
    """Create a trip with its 1:1 preferences row."""
    trip = Trip(
        user_id=user.id,
        destination=payload.destination.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        budget=payload.budget,
        currency=payload.currency.upper(),
        travelers=payload.travelers,
        natural_language_request=payload.natural_language_request,
    )
    trip.preferences = TripPreference(
        interests=[i.value for i in payload.preferences.interests],
        travel_style=payload.preferences.travel_style.value,
        daily_start_time=payload.preferences.daily_start_time,
        daily_end_time=payload.preferences.daily_end_time,
        accessibility_required=payload.preferences.accessibility_required,
        accessibility_notes=payload.preferences.accessibility_notes,
        additional_preferences=payload.preferences.additional_preferences,
    )
    session.add(trip)
    session.flush()
    logger.info("Created trip %s for user %s.", trip.id, user.id)
    return trip


def list_trips(session: Session, user: User, *, limit: int = 50, offset: int = 0) -> list[Trip]:
    """List the user's trips ordered by creation time (newest first)."""
    stmt = (
        select(Trip)
        .where(Trip.user_id == user.id)
        .order_by(Trip.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt))


def update_trip(session: Session, trip: Trip, payload: TripUpdate) -> Trip:
    """Apply a partial update, revalidating date ordering when dates change."""
    data = payload.model_dump(exclude_unset=True)

    new_start = data.get("start_date", trip.start_date)
    new_end = data.get("end_date", trip.end_date)
    if isinstance(new_start, date) and isinstance(new_end, date) and new_end < new_start:
        raise ValidationError("end_date must be on or after start_date.")

    if "status" in data and data["status"] is not None:
        allowed = {s.value for s in TripStatus}
        if data["status"] not in allowed:
            raise ValidationError(
                f"Invalid status '{data['status']}'. Allowed: {sorted(allowed)}."
            )

    preference_fields = {"interests", "travel_style", "daily_start_time", "daily_end_time",
                         "accessibility_required", "accessibility_notes", "additional_preferences"}
    trip_fields = {k: v for k, v in data.items() if k not in preference_fields}

    for field, value in trip_fields.items():
        if value is None:
            continue
        setattr(trip, field, value)

    if trip.currency:
        trip.currency = trip.currency.upper()

    pref_payload = data.get("preferences")
    if isinstance(pref_payload, dict):
        prefs = trip.preferences or TripPreference(trip_id=trip.id)
        interests = pref_payload.get("interests")
        if interests is not None:
            prefs.interests = [i.value if hasattr(i, "value") else str(i) for i in interests]
        style = pref_payload.get("travel_style")
        if style is not None:
            prefs.travel_style = style.value if hasattr(style, "value") else str(style)
        for field in ("daily_start_time", "daily_end_time", "accessibility_required",
                      "accessibility_notes", "additional_preferences"):
            if field in pref_payload and pref_payload[field] is not None:
                setattr(prefs, field, pref_payload[field])
        if trip.preferences is None:
            prefs.trip_id = trip.id
            trip.preferences = prefs

    session.flush()
    return trip


def archive_trip(session: Session, trip: Trip) -> Trip:
    """Archive a trip (soft delete preserving history)."""
    trip.status = TripStatus.ARCHIVED.value
    session.flush()
    return trip


def delete_trip(session: Session, trip: Trip) -> None:
    """Hard-delete a trip and all dependent records (cascades)."""
    session.delete(trip)
    session.flush()


def get_trip_preferences(trip: Trip) -> TripPreference:
    """Return the trip preferences, creating an empty structured row if absent."""
    if trip.preferences is None:
        trip.preferences = TripPreference(
            trip_id=trip.id,
            interests=[],
            travel_style=TravelStyle.BALANCED.value,
        )
    return trip.preferences
