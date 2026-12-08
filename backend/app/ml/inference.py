"""ML inference with schema validation and safe fallback.

Loads the active model version (registered in the database) when available.
Model unavailability is never hidden: callers receive None and fall back to
the deterministic rule policy, which is the documented safe behavior.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.features import extract_single_feature_vector, feature_names
from app.models.research import MLModelVersion

logger = logging.getLogger(__name__)

_bundle_cache: dict[str, Optional[dict[str, Any]]] = {}


def load_active_bundle(session: Session, model_type: str = "RandomForestClassifier") -> Optional[dict[str, Any]]:
    """Load the active model bundle of a type from the DB registry.

    Returns None (with a logged reason) when no active version exists, the
    file is missing, or the stored feature schema no longer matches.
    """
    cache_key = f"{model_type}:{session.bind.url if session.bind else 'default'}"
    if cache_key in _bundle_cache:
        return _bundle_cache[cache_key]

    row = session.query(MLModelVersion).filter(
        MLModelVersion.model_type == model_type,
        MLModelVersion.is_active.is_(True),
    ).order_by(MLModelVersion.trained_at.desc()).first()

    if row is None:
        _bundle_cache[cache_key] = None
        return None

    path = Path(row.file_path)
    if not path.exists():
        logger.warning("Active %s bundle file missing at %s; falling back to rules.", model_type, path)
        _bundle_cache[cache_key] = None
        return None

    try:
        bundle = joblib.load(path)
    except Exception as exc:  # corrupted bundle must not break requests
        logger.warning("Failed to load %s bundle: %s", model_type, exc)
        _bundle_cache[cache_key] = None
        return None

    if list(bundle.get("feature_names", [])) != feature_names():
        logger.warning("Model feature schema mismatch for %s; discarding bundle.", model_type)
        _bundle_cache[cache_key] = None
        return None

    _bundle_cache[cache_key] = bundle
    return bundle


def reset_bundle_cache() -> None:
    """Clear the bundle cache (after retraining)."""
    _bundle_cache.clear()


def predict_action(
    feature_vector: np.ndarray,
    bundle: dict[str, Any],
) -> Optional[dict[str, Any]]:
    """Predict the decision action and class probabilities from a bundle."""
    model = bundle.get("model")
    classes = list(bundle.get("classes", []))
    if model is None:
        return None
    try:
        vec = feature_vector
        if bundle.get("model_type") == "LogisticRegression" and bundle.get("scaler") is not None:
            vec = bundle["scaler"].transform(feature_vector)
        pred = model.predict(vec)[0]
        predicted_label = pred if isinstance(pred, str) else classes[pred]

        probabilities: dict[str, float] = {}
        if hasattr(model, "predict_proba"):
            p_vals = model.predict_proba(vec)[0]
            for cls_name, p in zip(list(model.classes_), p_vals):
                probabilities[str(cls_name)] = round(float(p), 4)

        return {
            "predicted_action": str(predicted_label),
            "confidence": probabilities.get(str(predicted_label), 1.0),
            "class_probabilities": probabilities,
            "model_type": bundle.get("model_type", "Unknown"),
            "model_version": bundle.get("version", "unknown"),
        }
    except Exception as exc:  # noqa: BLE001 - inference failures degrade to rules
        logger.warning("Prediction failed: %s", exc)
        return None


def predict_from_assessment(
    session: Session,
    assessment: dict[str, Any],
    disruption_type: str,
) -> Optional[dict[str, Any]]:
    """End-to-end inference from an evidence assessment result."""
    bundle = load_active_bundle(session)
    if bundle is None:
        return None
    vector = extract_single_feature_vector(assessment, disruption_type=disruption_type)
    prediction = predict_action(vector, bundle)
    if prediction:
        prediction["model_version"] = f"{prediction.get('model_version')}@{bundle.get('accuracy')}"
    return prediction
