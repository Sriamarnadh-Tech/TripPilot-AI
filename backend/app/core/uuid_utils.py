"""Small UUID parsing helper shared across services and dependencies."""

from __future__ import annotations

import uuid
from typing import Optional


def parse_uuid(value: object) -> Optional[uuid.UUID]:
    """Parse a UUID from a string/object; None when invalid."""
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None
