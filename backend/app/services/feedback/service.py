"""Traveller feedback CRUD with ownership enforcement."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.models.feedback import FeedbackCategory, UserFeedback
from app.models.trip import Trip
from app.models.user import User
from app.schemas.feedback import FeedbackCreate

logger = logging.getLogger(__name__)

ALLOWED_CATEGORIES = {c.value for c in FeedbackCategory}


def create_feedback(
    session: Session,
    user: User,
    trip: Trip,
    payload: FeedbackCreate,
) -> UserFeedback:
    """Persist feedback attached to a trip (and optionally a decision)."""
    if payload.category not in ALLOWED_CATEGORIES:
        raise ValidationError(
            f"Invalid feedback category '{payload.category}'. Allowed: {sorted(ALLOWED_CATEGORIES)}."
        )

    decision_record_id = payload.decision_record_id
    if decision_record_id:
        from app.models.decision import DecisionRecord

        decision = session.get(DecisionRecord, decision_record_id)
        if decision is None or decision.trip_id != trip.id:
            raise NotFoundError("Decision record not found for this trip.")

    feedback = UserFeedback(
        user_id=user.id,
        trip_id=trip.id,
        decision_record_id=decision_record_id,
        rating=payload.rating,
        comments=payload.comments,
        category=payload.category,
        correction=payload.correction,
    )
    session.add(feedback)
    session.flush()
    logger.info("Recorded feedback %s for trip %s.", feedback.id, trip.id)
    return feedback


def list_trip_feedback(session: Session, trip: Trip) -> list[UserFeedback]:
    """List feedback for a trip (trip owner only)."""
    return list(session.scalars(
        select(UserFeedback)
        .where(UserFeedback.trip_id == trip.id)
        .order_by(UserFeedback.created_at.desc())
    ))
