"""Feedback schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class FeedbackCreate(BaseModel):
    """Feedback submission payload."""

    rating: int = Field(ge=1, le=5)
    comments: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="decision_quality")
    decision_record_id: Optional[str] = None
    correction: Optional[dict] = None


class FeedbackOut(UuidCoercionMixin):
    """Feedback record representation (owner-visible)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    decision_record_id: Optional[str] = None
    rating: int
    comments: str
    category: str
    correction: Optional[dict] = None
    created_at: datetime


class FeedbackListResponse(BaseModel):
    """Feedback records for a trip."""

    feedback: list[FeedbackOut]
