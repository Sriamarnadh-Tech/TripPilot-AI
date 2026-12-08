"""Trip and trip preference schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import UuidCoercionMixin

from app.core.config import get_settings

INTEREST_VALUES = {"nature", "adventure", "history", "food", "shopping", "relaxation"}
TRAVEL_STYLE_VALUES = {"budget_friendly", "balanced", "comfort"}


def _validate_hhmm(value: str) -> str:
    """Validate an HH:MM time string."""
    try:
        time.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid time '{value}'; expected HH:MM.") from exc
    return value


class InterestEnum(str, Enum):
    """Traveller interest values."""

    NATURE = "nature"
    ADVENTURE = "adventure"
    HISTORY = "history"
    FOOD = "food"
    SHOPPING = "shopping"
    RELAXATION = "relaxation"


class TravelStyleEnum(str, Enum):
    """Travel style values."""

    BUDGET_FRIENDLY = "budget_friendly"
    BALANCED = "balanced"
    COMFORT = "comfort"


class TripPreferenceIn(BaseModel):
    """Preference fields accepted on trip creation/update."""

    interests: list[InterestEnum] = Field(default_factory=list)
    travel_style: TravelStyleEnum = TravelStyleEnum.BALANCED
    daily_start_time: str = "09:00"
    daily_end_time: str = "20:00"
    accessibility_required: bool = False
    accessibility_notes: Optional[str] = Field(default=None, max_length=1000)
    additional_preferences: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_times(self) -> "TripPreferenceIn":
        """Validate daily window times."""
        _validate_hhmm(self.daily_start_time)
        _validate_hhmm(self.daily_end_time)
        return self


class TripCreate(BaseModel):
    """Trip creation payload.

    Essential fields are required rather than defaulted: the API never invents
    missing traveller preferences.
    """

    destination: str = Field(min_length=1, max_length=150)
    start_date: date
    end_date: date
    budget: Decimal = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    travelers: int = Field(default=1, ge=1, le=20)
    preferences: TripPreferenceIn = Field(default_factory=TripPreferenceIn)
    natural_language_request: Optional[str] = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _validate_dates(self) -> "TripCreate":
        """Validate ordering and maximum trip length."""
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        max_days = get_settings().trip_max_days
        if (self.end_date - self.start_date).days + 1 > max_days:
            raise ValueError(f"Trips may span at most {max_days} days.")
        return self


class TripUpdate(BaseModel):
    """Trip update payload; only provided fields change."""

    destination: Optional[str] = Field(default=None, min_length=1, max_length=150)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: Optional[Decimal] = Field(default=None, gt=0)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    travelers: Optional[int] = Field(default=None, ge=1, le=20)
    status: Optional[str] = None
    preferences: Optional[TripPreferenceIn] = None


class TripPreferenceOut(UuidCoercionMixin):
    """Preference representation returned to clients."""

    model_config = ConfigDict(from_attributes=True)

    interests: list[str]
    travel_style: str
    daily_start_time: str
    daily_end_time: str
    accessibility_required: bool
    accessibility_notes: Optional[str] = None
    additional_preferences: dict[str, object]


class TripOut(UuidCoercionMixin):
    """Trip representation returned to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    destination: str
    start_date: date
    end_date: date
    budget: Decimal
    currency: str
    travelers: int
    status: str
    current_revision_number: int
    destination_resolved: Optional[str] = None
    destination_latitude: Optional[float] = None
    destination_longitude: Optional[float] = None
    preferences: Optional[TripPreferenceOut] = None
    created_at: datetime
    updated_at: datetime
