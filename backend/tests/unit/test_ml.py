"""ML pipeline and research evaluation unit tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.ml.dataset import ACTION_CLASSES, FEATURE_NAMES, generate_synthetic_dataset
from app.ml.evaluation import run as run_evaluation
from app.ml.features import extract_single_feature_vector, feature_names

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def test_dataset_reproducible():
    df1 = generate_synthetic_dataset(n_samples=100, seed=7)
    df2 = generate_synthetic_dataset(n_samples=100, seed=7)
    assert df1.equals(df2)


def test_dataset_covers_all_actions():
    df = generate_synthetic_dataset(n_samples=1200, seed=42)
    assert set(df["target_action"].unique()) == set(ACTION_CLASSES)
    assert set(df["archetype"].unique()) == {
        "genuine_strong", "genuine_uncertain", "false_high_confidence",
        "stale_expired", "conflicting_reports", "weak_rumor", "reopening_notice",
    }


def test_feature_vector_order_matches_names():
    assessment = {
        "status": "strong_evidence",
        "components": {
            "reported_confidence": 0.9,
            "source_reliability": 0.9,
            "freshness_score": 0.8,
            "corroboration_score": 0.5,
            "location_relevance": 1.0,
            "evidence_score": 0.85,
            "age_hours": 2.0,
            "corroborating_source_count": 2,
            "conflict_count": 0,
        },
    }
    vector = extract_single_feature_vector(assessment, disruption_type="weather")
    assert vector.shape == (1, len(FEATURE_NAMES))
    assert feature_names() == FEATURE_NAMES
    assert vector[0][0] == 0.9  # reported_confidence first
    assert vector[0][11] == 1.0  # weather one-hot


def test_expired_flag_in_feature_vector():
    assessment = {"status": "expired", "components": {}}
    vector = extract_single_feature_vector(assessment, disruption_type="other")
    assert vector[0][10] == 1.0


def test_training_and_registry(db_session, monkeypatch):
    """Small-scale training registers active versions and inference works."""
    from app.ml.inference import load_active_bundle, predict_from_assessment, reset_bundle_cache
    from app.ml.training import train_and_evaluate_models

    monkeypatch.setenv("ML_DEFAULT_SAMPLES", "200")
    result = train_and_evaluate_models(db_session, n_samples=200, seed=3)
    reset_bundle_cache()

    assert result["metrics"]["random_forest"]["accuracy"] > 0.3
    assert len(result["model_version_ids"]) == 2

    bundle = load_active_bundle(db_session)
    assert bundle is not None
    assert bundle["model_type"] == "RandomForestClassifier"

    assessment = {
        "status": "strong_evidence",
        "components": {
            "reported_confidence": 0.95, "source_reliability": 0.95,
            "freshness_score": 0.9, "corroboration_score": 1.0,
            "location_relevance": 1.0, "evidence_score": 0.92, "age_hours": 1.0,
            "corroborating_source_count": 3, "conflict_count": 0,
        },
    }
    prediction = predict_from_assessment(db_session, assessment, "weather")
    assert prediction is not None
    assert prediction["predicted_action"] in ACTION_CLASSES


def test_inference_without_model_returns_none(db_session):
    from app.ml.inference import predict_from_assessment

    assessment = {"status": "uncertain", "components": {"evidence_score": 0.5}}
    assert predict_from_assessment(db_session, assessment, "weather") is None


def test_feature_names_length_is_fourteen():
    assert len(FEATURE_NAMES) == 14


def test_benchmark_runner(db_session):
    from app.ml.benchmarking import run_full_benchmark

    results = run_full_benchmark(db_session, n_samples=100, seed=11)
    assert len(results["policies_evaluated"]) == 7
    for policy in results["policy_metrics"].values():
        assert 0 <= policy["accuracy"] <= 1
        assert len(policy["confusion_matrix"]) == 4
    assert results["repair_quality"]["activity_preservation_rate"] >= 0.5
    assert "synthetic" in results["limitations"][0].casefold()


def test_synthetic_policy_checks_all_pass():
    """The eight handcrafted scenarios must match expected actions."""
    output = run_evaluation()
    assert output["metrics"]["incorrect_count"] == 0
    assert output["metrics"]["scenario_count"] == 8


def test_assessment_components_are_exposed():
    """Component breakdown is exposed so scores stay interpretable heuristics,
    never presented as calibrated probabilities."""
    from app.services.evidence.assessment_engine import assess_evidence

    assessment = assess_evidence(
        {
            "disruption_type": "weather",
            "source": "s",
            "observed_at": (NOW - timedelta(hours=1)).isoformat(),
            "confidence": 0.5,
            "claim": "closed",
        },
        now=NOW,
    )
    assert isinstance(assessment["components"]["evidence_score"], float)
    assert assessment["components"]["freshness_score"] <= 1.0


def test_numpy_in_feature_extraction_stays_float32():
    assessment = {"status": "uncertain", "components": {}}
    vector = extract_single_feature_vector(assessment, "transport")
    assert vector.dtype == np.float32
