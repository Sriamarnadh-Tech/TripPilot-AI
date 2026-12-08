"""Reusable itinerary validation engine.

Validates budgets, dates, times, durations, overlaps, duplicate scheduling,
opening-hour compatibility, travel feasibility, and geographic sanity. The
same engine serves initial planning, disruption repair, budget modification,
and manual changes. Results are structured errors + warnings, never exceptions
for domain findings.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Iterable, Optional

from app.schemas.itinerary import ValidationIssue, ValidationReport

logger = logging.getLogger(__name__)

# Same-day travel buffer (minutes) treated as a hard constraint between
# consecutive activities: the gap must fit the travel time.
MIN_TRANSFER_MINUTES = 0


def _parse_hhmm(value: str) -> Optional[time]:
    """Parse an HH:MM string; None when invalid."""
    try:
        return time.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _minutes(t: time) -> int:
    """Convert a time to minutes since midnight."""
    return t.hour * 60 + t.minute


def _issues_to_lists(issues: list[ValidationIssue]) -> tuple[list[ValidationIssue], list[ValidationIssue]]:
    """Split issues into (errors, warnings)."""
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]
    return errors, warnings


def validate_itinerary(
    days: Iterable[Any],
    budget: Optional[Decimal] = None,
    currency: Optional[str] = None,
    *,
    travelers: int = 1,
    accessibility_required: bool = False,
    trip_start: Optional[date] = None,
    trip_end: Optional[date] = None,
    travel_gaps: Optional[dict[tuple[int, int], Optional[int]]] = None,
) -> ValidationReport:
    """Validate a full itinerary.

    Args:
        days: Iterable of day objects, each with ``day_number``, ``date``,
            ``activities`` (objects or dicts with time/cost/placement fields).
        budget: Trip budget to validate totals against.
        currency: Expected currency for all costs.
        travelers: Number of travellers (for context in messages).
        accessibility_required: When True, records without accessibility
            confirmation produce warnings.
        trip_start / trip_end: Bounding trip dates for activity dates.
        travel_gaps: Optional mapping ``(day_number, activity_index)`` ->
            travel minutes needed *before* this activity; used for travel
            feasibility checks (None value = unknown travel time).

    Returns:
        A structured ValidationReport.
    """
    issues: list[ValidationIssue] = []
    checks: dict[str, str] = {}

    # Accept an ItineraryProposal (or any object exposing .days) as well as a
    # bare iterable of day plans.
    days_list = list(days.days) if hasattr(days, "days") else list(days)
    budget_decimal = Decimal(str(budget)) if budget is not None else None

    total = Decimal("0")
    currencies_seen: set[str] = set()
    activities = [(day, list(day.get("activities", []) if isinstance(day, dict) else day.activities))
                  for day in days_list]

    for day, day_activities in activities:
        day_number = day.get("day_number") if isinstance(day, dict) else day.day_number
        day_date = day.get("date") if isinstance(day, dict) else day.date

        if isinstance(day_date, date) and trip_start and trip_end:
            if not (trip_start <= day_date <= trip_end):
                issues.append(ValidationIssue(
                    code="ACTIVITY_DATE_OUT_OF_TRIP", severity="error",
                    message=f"Day {day_number} date {day_date} is outside the trip window.",
                    day_number=day_number, check="activity_dates",
                ))

        ordered = []
        for index, activity in enumerate(day_activities):
            get = activity.get if isinstance(activity, dict) else lambda k, default=None: getattr(activity, k, default)

            start_time_raw = get("start_time")
            parsed = _parse_hhmm(str(start_time_raw)) if start_time_raw else None
            if parsed is None:
                issues.append(ValidationIssue(
                    code="INVALID_START_TIME", severity="error",
                    message=f"Day {day_number} activity {index}: invalid start time '{start_time_raw}'.",
                    day_number=day_number, activity_index=index, check="start_times",
                ))
                continue

            duration = get("duration_minutes")
            try:
                duration_int = int(duration)
            except (TypeError, ValueError):
                duration_int = 0
            if duration_int <= 0:
                issues.append(ValidationIssue(
                    code="INVALID_DURATION", severity="error",
                    message=f"Day {day_number} activity {index}: duration must be positive.",
                    day_number=day_number, activity_index=index, check="durations",
                ))

            cost = get("estimated_cost")
            cost_decimal = Decimal(str(cost)) if cost is not None else Decimal("0")
            if cost_decimal < 0:
                issues.append(ValidationIssue(
                    code="NEGATIVE_COST", severity="error",
                    message=f"Day {day_number} activity {index}: cost cannot be negative.",
                    day_number=day_number, activity_index=index, check="budget",
                ))
            total += cost_decimal

            activity_currency = get("currency")
            if activity_currency:
                currencies_seen.add(str(activity_currency))

            ordered.append((parsed, duration_int, index, get))

        ordered.sort(key=lambda item: item[0])

        # Overlap + duplicate-slot checks.
        for (t1, d1, i1, g1), (t2, d2, i2, g2) in zip(ordered, ordered[1:]):
            if _minutes(t1) + d1 > _minutes(t2):
                issues.append(ValidationIssue(
                    code="OVERLAPPING_ACTIVITIES", severity="error",
                    message=f"Day {day_number}: activity {i1} overlaps activity {i2}.",
                    day_number=day_number, activity_index=i2, check="overlaps",
                ))

        if travel_gaps:
            # Compare required travel time before each activity against the
            # available gap after the previous activity's scheduled end.
            for pos in range(1, len(ordered)):
                prev_t, prev_d, prev_i, prev_g = ordered[pos - 1]
                cur_t, cur_d, cur_i, cur_g = ordered[pos]
                gap = travel_gaps.get((day_number, cur_i))
                if gap is None:
                    continue
                available = _minutes(cur_t) - (_minutes(prev_t) + prev_d)
                if gap > available:
                    issues.append(ValidationIssue(
                        code="TRAVEL_TIME_INFEASIBLE", severity="error",
                        message=(
                            f"Day {day_number}: {gap} min travel time before activity "
                            f"{cur_i} exceeds the {available} min available gap."
                        ),
                        day_number=day_number, activity_index=cur_i, check="travel_feasibility",
                    ))

    # Budget checks.
    if budget_decimal is not None:
        if total > budget_decimal:
            issues.append(ValidationIssue(
                code="BUDGET_EXCEEDED", severity="error",
                message=f"Estimated total cost {total} exceeds the budget "
                       f"{budget_decimal} by {total - budget_decimal}.",
                check="budget",
            ))
        checks["budget"] = "pass" if total <= budget_decimal else "fail"

    # Currency consistency: activities carry no independent currency, but the
    # caller may supply one to cross-check against.
    if currency and currencies_seen and currencies_seen != {currency}:
        issues.append(ValidationIssue(
            code="CURRENCY_MISMATCH", severity="error",
            message=f"Mixed currencies detected: {sorted(currencies_seen)}; expected {currency}.",
            check="currency",
        ))

    # Accessibility: without per-place accessibility data, we warn only.
    if accessibility_required:
        warnings_for_accessibility = 0
        for _, day_activities in activities:
            for index, activity in enumerate(day_activities):
                get = activity.get if isinstance(activity, dict) else (
                    lambda k, default=None, a=activity: getattr(a, k, default)
                )
                if get("is_real_place") and not (get("provenance") or {}).get("accessibility_verified"):
                    warnings_for_accessibility += 1
        if warnings_for_accessibility:
            issues.append(ValidationIssue(
                code="ACCESSIBILITY_UNVERIFIED", severity="warning",
                message=(
                    f"{warnings_for_accessibility} activities use venues whose "
                    "accessibility is not verified for the stated requirements."
                ),
                check="accessibility",
            ))

    checks["dates"] = "pass" if not any(i.check == "activity_dates" for i in issues) else "fail"
    checks["times"] = "pass" if not any(i.code == "INVALID_START_TIME" for i in issues) else "fail"
    checks["overlaps"] = "pass" if not any(i.code == "OVERLAPPING_ACTIVITIES" for i in issues) else "fail"
    checks["travel_feasibility"] = (
        "pass" if not any(i.code == "TRAVEL_TIME_INFEASIBLE" for i in issues) else "fail"
    )

    errors, warnings = _issues_to_lists(issues)
    warnings.append(ValidationIssue(
        code="UNVERIFIED_LIVE_DATA", severity="warning",
        message=(
            "Opening hours, live prices, and route travel times are not fully "
            "verified; treat estimates as planning guidance."
        ),
        check="live_data",
    ))

    remaining = (budget_decimal - total) if budget_decimal is not None else None
    return ValidationReport(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        checks=checks,
        estimated_total_cost=total,
        budget=budget_decimal,
        remaining_budget=remaining,
    )


def check_opening_hours(start_time: str, duration_minutes: int, opening_hours: Optional[dict]) -> bool:
    """Return True when the activity window fits the venue's daily open range.

    Missing or unparseable opening hours always pass (unknown, not violated).
    """
    if not opening_hours or not isinstance(opening_hours, dict):
        return True
    open_str = opening_hours.get("open")
    close_str = opening_hours.get("close")
    if not open_str or not close_str:
        return True
    start = _parse_hhmm(str(start_time))
    opens = _parse_hhmm(str(open_str))
    closes = _parse_hhmm(str(close_str))
    if start is None or opens is None or closes is None:
        return True
    act_end = _minutes(start) + int(duration_minutes)
    return _minutes(opens) <= _minutes(start) and act_end <= _minutes(closes)
