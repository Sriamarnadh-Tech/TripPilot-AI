"""Feature extraction from live assessments for ML inference."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.ml.dataset import FEATURE_NAMES


def extract_single_feature_vector(
    assessment: dict[str, Any],
    disruption_type: str = "weather",
) -> np.ndarray:
    """Build the ordered 14-feature vector from an assess_evidence result."""
    comp = assessment.get("components", {})
    vector = np.array([
        comp.get("reported_confidence", 0.5),
        comp.get("source_reliability", 0.5),
        comp.get("freshness_score", 0.5),
        comp.get("corroboration_score", 0.0),
        comp.get("location_relevance", 1.0),
        comp.get("evidence_score", 0.5),
        comp.get("age_hours", 1.0),
        comp.get("corroborating_source_count", 0),
        comp.get("conflict_count", 0),
        1 if comp.get("conflict_count", 0) > 0 else 0,
        1 if assessment.get("status") == "expired" else 0,
        1 if disruption_type == "weather" else 0,
        1 if disruption_type == "closure" else 0,
        1 if disruption_type == "transport" else 0,
    ], dtype=np.float32).reshape(1, -1)
    return vector


def feature_names() -> list[str]:
    """Return the canonical feature-name order."""
    return list(FEATURE_NAMES)
