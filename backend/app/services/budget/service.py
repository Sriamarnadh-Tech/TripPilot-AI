"""Dynamic budget management and cost recalculation.

Currency rules are strict: all activity costs must share the trip's currency.
No exchange-rate conversion is ever invented.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.schemas.itinerary import ItineraryProposal

logger = logging.getLogger(__name__)


def recalculate_costs(proposal: ItineraryProposal) -> Decimal:
    """Recompute daily and total estimated costs; returns the total."""
    proposal.recalculate_costs()
    return proposal.estimated_total_cost


def repair_itinerary_budget(
    proposal: ItineraryProposal,
    budget: Decimal,
) -> tuple[ItineraryProposal, list[dict[str, Any]]]:
    """Scale down estimated activity costs to satisfy a budget.

    Cost floors come from configuration (``BUDGET_MIN_ACTIVITY_COST``). This
    adjusts *estimates* — it does not claim to find cheaper real venues.

    Returns:
        (adjusted proposal, list of change records)

    Raises:
        ValidationError: the budget cannot be met under the minimum cost
            constraint, or the budget is negative.
    """
    settings = get_settings()
    minimum_activity_cost = Decimal(str(settings.budget_min_activity_cost))

    if budget < 0:
        raise ValidationError("Budget cannot be negative.")
    if minimum_activity_cost < 0:
        raise ValidationError("Minimum activity cost cannot be negative.")

    if not proposal.days or all(not d.activities for d in proposal.days):
        return proposal, []

    original_total = Decimal("0")
    for day in proposal.days:
        for act in day.activities:
            original_total += act.estimated_cost

    if original_total <= budget:
        return proposal, []

    minimum_total = Decimal("0")
    for day in proposal.days:
        for act in day.activities:
            minimum_total += min(act.estimated_cost, minimum_activity_cost)

    if minimum_total > budget:
        raise ValidationError(
            "The requested budget cannot be satisfied under the configured "
            f"minimum activity cost constraint (minimum estimated total {minimum_total}, "
            f"requested budget {budget})."
        )

    excess = original_total - budget
    changes: list[dict[str, Any]] = []

    # Reduce the most expensive activities first.
    ranked = sorted(
        ((day.day_number, act, index) for day in proposal.days for index, act in enumerate(day.activities)),
        key=lambda item: item[1].estimated_cost,
        reverse=True,
    )

    for day_number, act, index in ranked:
        if excess <= 0:
            break
        old_cost = act.estimated_cost
        floor_cost = min(old_cost, minimum_activity_cost)
        available_reduction = old_cost - floor_cost
        if available_reduction <= 0:
            continue
        reduction = min(available_reduction, excess)
        act.estimated_cost = old_cost - reduction
        excess -= reduction
        changes.append({
            "day": day_number,
            "activity_index": index,
            "activity": act.title,
            "old_cost": str(old_cost),
            "new_cost": str(act.estimated_cost),
            "reason": "Adjusted estimated cost within the configured minimum-cost constraint.",
        })

    proposal.recalculate_costs()

    if proposal.estimated_total_cost > budget:
        raise ValidationError(
            "Unable to satisfy the requested budget under the configured "
            "minimum activity cost constraint."
        )
    return proposal, changes
