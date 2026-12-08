"""Research / benchmark schemas."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class BenchmarkRunRequest(BaseModel):
    """Run the reproducible seven-policy benchmark."""

    n_scenarios: int = Field(default=200, ge=50, le=2000)
    seed: int = Field(default=42, ge=0)


class TrainingRequest(BaseModel):
    """Train decision models on the synthetic dataset."""

    n_samples: int = Field(default=1200, ge=100, le=20000)
    seed: int = Field(default=42, ge=0)


class TrainingResponse(BaseModel):
    """Training outcome with evaluation metrics."""

    metrics: dict
    model_version_ids: list[str]
    disclaimer: str = Field(
        default=(
            "Models are trained on synthetic disruption scenarios. Reported "
            "metrics describe benchmark performance and do not demonstrate "
            "real-world accuracy."
        )
    )


class BenchmarkResponse(BaseModel):
    """Benchmark results payload."""

    results: dict
    benchmark_run_id: Optional[str] = None
