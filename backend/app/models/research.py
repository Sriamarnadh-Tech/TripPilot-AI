"""Research artifacts: ML model versions and benchmark runs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB  # noqa: F401
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utcnow

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class MLModelVersion(TimestampMixin, Base):
    """Metadata for one persisted trained-model bundle."""

    __tablename__ = "ml_model_versions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    model_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    feature_names: Mapped[list] = mapped_column(JSONVariant, nullable=False)
    classes: Mapped[list] = mapped_column(JSONVariant, nullable=False)
    metrics: Mapped[Optional[dict]] = mapped_column(JSONVariant, nullable=True)
    n_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class BenchmarkRun(TimestampMixin, Base):
    """One execution of the seven-policy benchmark."""

    __tablename__ = "benchmark_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    n_scenarios: Mapped[int] = mapped_column(Integer, nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    results: Mapped[dict] = mapped_column(JSONVariant, nullable=False)
    triggered_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
