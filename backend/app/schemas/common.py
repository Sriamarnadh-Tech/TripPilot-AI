"""Shared schema helpers: UUID coercion mixin for from_attributes models."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, field_validator


def _coerce(value: Any) -> Any:
    """Recursively convert UUID instances to strings for JSON serialization."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {k: _coerce(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_coerce(v) for v in value]
    return value


class UuidCoercionMixin(BaseModel):
    """Coerces UUID objects to strings before field validation.

    Applied to every response model that reads from ORM attributes, since the
    models use ``sqlalchemy.Uuid`` primary keys/foreign keys.
    """

    @field_validator("*", mode="before")
    @classmethod
    def _coerce_uuid_fields(cls, value: Any) -> Any:
        """Convert UUID instances to strings recursively."""
        return _coerce(value)
