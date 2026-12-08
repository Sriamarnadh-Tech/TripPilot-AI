"""Itinerary schemas (proposals, snapshots, validation reports)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UuidCoercionMixin


class ActivityProposal(UuidCoercionMixin):
    """One activity inside an itinerary proposal."""

    day_number: int = Field(ge=1)
    date: date
    start_time: str
    duration_minutes: int = Field(gt=0)
    title: str
    category: Optional[str] = None
    description: Optional[str] = None
    estimated_cost: Decimal = Field(ge=0, default=Decimal("0"))
    cost_is_estimate: bool = True
    place_id: Optional[str] = None
    place_provider: Optional[str] = None
    place_provider_id: Optional[str] = None
    is_real_place: bool = False
    interest_match: Optional[str] = None
    data_source: Optional[str] = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    opening_hours: Optional[dict] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    planning_note: Optional[str] = None


class DayPlanProposal(BaseModel):
    """One day of an itinerary proposal."""

    day_number: int = Field(ge=1)
    date: date
    destination: str
    activities: list[ActivityProposal]
    estimated_daily_cost: Decimal = Decimal("0")


class ItineraryProposal(BaseModel):
    """A complete itinerary proposal produced by planning."""

    days: list[DayPlanProposal]
    estimated_total_cost: Decimal = Decimal("0")
    currency: str = "INR"
    notes: list[str] = Field(default_factory=list)

    def recalculate_costs(self) -> None:
        """Recompute per-day and total estimated costs from activities."""
        total = Decimal("0")
        for day in self.days:
            day.estimated_daily_cost = sum(
                (a.estimated_cost for a in day.activities), Decimal("0")
            )
            total += day.estimated_daily_cost
        self.estimated_total_cost = total


class ActivityOut(ActivityProposal):
    """Persisted activity representation."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[str] = None


class DayPlanOut(BaseModel):
    """Persisted day plan representation."""

    day_number: int
    date: date
    activities: list[ActivityOut]
    estimated_daily_cost: Decimal


class ItineraryOut(BaseModel):
    """Persisted itinerary snapshot."""

    id: str
    trip_id: str
    revision_number: int
    role: str
    source: str
    is_original: bool
    is_current: bool
    validation: Optional[dict] = None
    days: list[DayPlanOut]
    estimated_total_cost: Decimal
    currency: str


class ValidationIssue(BaseModel):
    """A single validation finding."""

    code: str
    severity: str  # "error" | "warning"
    message: str
    day_number: Optional[int] = None
    activity_index: Optional[int] = None
    check: Optional[str] = None


class ValidationReport(BaseModel):
    """Structured validation outcome."""

    is_valid: bool
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    checks: dict[str, str] = Field(default_factory=dict)
    estimated_total_cost: Decimal = Decimal("0")
    budget: Optional[Decimal] = None
    remaining_budget: Optional[Decimal] = None
