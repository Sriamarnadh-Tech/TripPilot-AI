"""Reproducible synthetic disruption-scenario dataset generation.

Preserved from the reference implementation: seven scenario archetypes with
explicit ground-truth disruption labels and optimal decision-action labels,
grouped to prevent leakage across related scenarios.
"""

from __future__ import annotations

import random
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import get_settings

FEATURE_NAMES = [
    "reported_confidence",
    "source_reliability",
    "freshness_score",
    "corroboration_score",
    "location_relevance",
    "evidence_score",
    "age_hours",
    "corroborating_source_count",
    "conflict_count",
    "has_conflicts",
    "is_expired",
    "disruption_type_weather",
    "disruption_type_closure",
    "disruption_type_transport",
]

ACTION_CLASSES = ["retain", "verify", "warn", "repair"]


def _weights() -> dict[str, float]:
    """Evidence weights from configuration (mirrors assessment engine)."""
    return get_settings().feature_weights


def generate_synthetic_dataset(n_samples: int = 1200, seed: int = 42) -> pd.DataFrame:
    """Generate reproducible scenarios with explicit ground truth and targets.

    Archetypes: genuine_strong, genuine_uncertain, false_high_confidence,
    stale_expired, conflicting_reports, weak_rumor, reopening_notice.
    """
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    w = _weights()

    records: list[dict[str, Any]] = []
    for i in range(n_samples):
        archetype = rng.choice([
            "genuine_strong",
            "genuine_uncertain",
            "false_high_confidence",
            "stale_expired",
            "conflicting_reports",
            "weak_rumor",
            "reopening_notice",
        ])
        disruption_type = rng.choice(["weather", "closure", "transport", "other"])

        if archetype in ("genuine_strong", "genuine_uncertain"):
            ground_truth_disrupted = True
        elif archetype in ("false_high_confidence", "weak_rumor", "reopening_notice"):
            ground_truth_disrupted = False
        else:  # stale_expired, conflicting_reports
            ground_truth_disrupted = rng.choice([True, False])

        if archetype == "genuine_strong":
            confidence = float(np_rng.uniform(0.80, 0.99))
            reliability = float(np_rng.uniform(0.85, 1.0))
            age_hours = float(np_rng.uniform(0.2, 3.0))
            corr_count = rng.randint(2, 5)
            conflict_count = 0
            is_expired = 0
            target_action = "repair"
        elif archetype == "genuine_uncertain":
            confidence = float(np_rng.uniform(0.50, 0.75))
            reliability = float(np_rng.uniform(0.50, 0.70))
            age_hours = float(np_rng.uniform(2.0, 8.0))
            corr_count = rng.choice([0, 1])
            conflict_count = 0
            is_expired = 0
            target_action = "verify"
        elif archetype == "false_high_confidence":
            confidence = float(np_rng.uniform(0.80, 0.95))
            reliability = float(np_rng.uniform(0.20, 0.45))
            age_hours = float(np_rng.uniform(0.5, 6.0))
            corr_count = 0
            conflict_count = rng.choice([0, 1])
            is_expired = 0
            target_action = "verify" if conflict_count > 0 or reliability > 0.35 else "retain"
        elif archetype == "stale_expired":
            confidence = float(np_rng.uniform(0.70, 0.95))
            reliability = float(np_rng.uniform(0.60, 0.90))
            age_hours = float(np_rng.uniform(14.0, 48.0))
            corr_count = rng.randint(0, 2)
            conflict_count = 0
            is_expired = 1
            target_action = "verify"
        elif archetype == "conflicting_reports":
            confidence = float(np_rng.uniform(0.75, 0.95))
            reliability = float(np_rng.uniform(0.70, 0.90))
            age_hours = float(np_rng.uniform(0.5, 5.0))
            corr_count = rng.randint(1, 3)
            conflict_count = rng.randint(1, 3)
            is_expired = 0
            target_action = "warn"
        elif archetype == "reopening_notice":
            confidence = float(np_rng.uniform(0.80, 0.95))
            reliability = float(np_rng.uniform(0.80, 0.95))
            age_hours = float(np_rng.uniform(0.2, 4.0))
            corr_count = rng.randint(1, 3)
            conflict_count = 0
            is_expired = 0
            target_action = "repair"
        else:  # weak_rumor
            confidence = float(np_rng.uniform(0.10, 0.40))
            reliability = float(np_rng.uniform(0.10, 0.40))
            age_hours = float(np_rng.uniform(1.0, 12.0))
            corr_count = 0
            conflict_count = 0
            is_expired = 0
            target_action = "retain"

        half_life = 4.0 if disruption_type == "weather" else (12.0 if disruption_type == "closure" else 6.0)
        freshness_score = float(np.exp(- (np.log(2) / half_life) * age_hours))
        corroboration_score = min(1.0, corr_count / 2.0)
        location_relevance = float(np_rng.uniform(0.85, 1.0))

        evidence_score = (
            w["confidence"] * confidence
            + w["source_reliability"] * reliability
            + w["freshness"] * freshness_score
            + w["corroboration"] * corroboration_score
            + w["location_relevance"] * location_relevance
        )

        records.append({
            "scenario_id": f"scen_{i:04d}",
            "group_id": f"grp_{i // 20}",
            "archetype": archetype,
            "disruption_type": disruption_type,
            "reported_confidence": round(confidence, 4),
            "source_reliability": round(reliability, 4),
            "freshness_score": round(freshness_score, 4),
            "corroboration_score": round(corroboration_score, 4),
            "location_relevance": round(location_relevance, 4),
            "evidence_score": round(evidence_score, 4),
            "age_hours": round(age_hours, 2),
            "corroborating_source_count": corr_count,
            "conflict_count": conflict_count,
            "has_conflicts": 1 if conflict_count > 0 else 0,
            "is_expired": is_expired,
            "disruption_type_weather": 1 if disruption_type == "weather" else 0,
            "disruption_type_closure": 1 if disruption_type == "closure" else 0,
            "disruption_type_transport": 1 if disruption_type == "transport" else 0,
            "ground_truth_disrupted": ground_truth_disrupted,
            "target_action": target_action,
        })

    return pd.DataFrame(records)


def extract_features(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Extract the feature matrix and target labels."""
    X = df[FEATURE_NAMES].to_numpy(dtype=np.float32)
    y = df["target_action"].to_numpy()
    return X, y, FEATURE_NAMES
