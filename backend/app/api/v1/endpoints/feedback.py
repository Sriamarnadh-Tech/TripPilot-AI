"""Feedback endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.dependencies import CurrentUser, SessionDep
from app.schemas.feedback import FeedbackCreate, FeedbackOut
from app.services.feedback.service import create_feedback, list_trip_feedback
from app.services.trip.trip_service import get_owned_trip

router = APIRouter(prefix="/trips", tags=["feedback"])


@router.post("/{trip_id}/feedback", response_model=FeedbackOut)
def submit_feedback(
    trip_id: str,
    payload: FeedbackCreate,
    user: CurrentUser,
    session: SessionDep,
) -> FeedbackOut:
    """Record traveller feedback (rating 1-5, comments, corrections)."""
    trip = get_owned_trip(session, trip_id, user)
    feedback = create_feedback(session, user, trip, payload)
    return FeedbackOut.model_validate(feedback)


@router.get("/{trip_id}/feedback", response_model=list[FeedbackOut])
def get_feedback(trip_id: str, user: CurrentUser, session: SessionDep) -> list[FeedbackOut]:
    """Retrieve the trip owner's feedback records (ownership enforced)."""
    trip = get_owned_trip(session, trip_id, user)
    records = list_trip_feedback(session, trip)
    return [FeedbackOut.model_validate(f) for f in records]
