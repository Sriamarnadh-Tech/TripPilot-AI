"""Model training with grouped splits, evaluation, and versioned persistence.

Training never runs at application startup; it is triggered explicitly via the
research API or CLI. Model bundles are persisted to the configured storage
directory and registered in ``ml_model_versions`` with their metrics.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
from sqlalchemy.orm import Session
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

from app.core.config import get_settings
from app.ml.dataset import ACTION_CLASSES, extract_features, generate_synthetic_dataset
from app.models.research import MLModelVersion

logger = logging.getLogger(__name__)

BUNDLE_VERSION = "1.0.0"


def _persist_bundle(
    bundle: dict[str, Any],
    path: Path,
) -> None:
    """Write a model bundle to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def train_and_evaluate_models(
    session: Session,
    *,
    n_samples: Optional[int] = None,
    seed: Optional[int] = None,
    triggered_by_user_id: Optional[object] = None,
) -> dict[str, Any]:
    """Train Logistic Regression and Random Forest models with no data leakage.

    Persists both bundles, registers them as MLModelVersion rows (Random Forest
    becomes the active inference model), and returns the evaluation metrics.
    """
    settings = get_settings()
    n_samples = n_samples or settings.ml_default_samples
    seed = seed if seed is not None else settings.ml_default_seed

    df = generate_synthetic_dataset(n_samples=n_samples, seed=seed)
    X, y, feature_names = extract_features(df)
    groups = df["group_id"].to_numpy()

    gss = GroupShuffleSplit(n_splits=1, test_size=settings.ml_test_size, random_state=seed)
    train_idx, test_idx = next(gss.split(X, y, groups=groups))
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    lr = LogisticRegression(max_iter=1000, random_state=seed, class_weight="balanced")
    lr.fit(X_train_scaled, y_train)
    y_pred_lr = lr.predict(X_test_scaled)

    rf = RandomForestClassifier(
        n_estimators=settings.ml_rf_estimators,
        max_depth=settings.ml_rf_max_depth,
        random_state=seed,
        class_weight="balanced",
    )
    rf.fit(X_train, y_train)
    y_pred_rf = rf.predict(X_test)

    metrics: dict[str, Any] = {
        "training_timestamp": datetime.now(timezone.utc).isoformat(),
        "n_samples": n_samples,
        "n_train": len(train_idx),
        "n_test": len(test_idx),
        "seed": seed,
        "feature_names": feature_names,
        "classes": ACTION_CLASSES,
        "logistic_regression": {
            "accuracy": round(float(accuracy_score(y_test, y_pred_lr)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred_lr, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y_test, y_pred_lr, average="weighted", zero_division=0)), 4),
            "classification_report": classification_report(y_test, y_pred_lr, output_dict=True, zero_division=0),
            "confusion_matrix": confusion_matrix(y_test, y_pred_lr, labels=ACTION_CLASSES).tolist(),
        },
        "random_forest": {
            "accuracy": round(float(accuracy_score(y_test, y_pred_rf)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred_rf, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y_test, y_pred_rf, average="weighted", zero_division=0)), 4),
            "classification_report": classification_report(y_test, y_pred_rf, output_dict=True, zero_division=0),
            "confusion_matrix": confusion_matrix(y_test, y_pred_rf, labels=ACTION_CLASSES).tolist(),
            "feature_importances": {
                name: round(float(imp), 4)
                for name, imp in zip(feature_names, rf.feature_importances_)
            },
        },
    }

    model_dir = settings.resolve_model_dir()
    rf_path = model_dir / "trip_pilot_rf_bundle.joblib"
    lr_path = model_dir / "trip_pilot_lr_bundle.joblib"

    rf_bundle = {
        "model_type": "RandomForestClassifier",
        "model": rf,
        "scaler": scaler,
        "feature_names": feature_names,
        "classes": ACTION_CLASSES,
        "version": BUNDLE_VERSION,
        "accuracy": metrics["random_forest"]["accuracy"],
        "macro_f1": metrics["random_forest"]["macro_f1"],
        "seed": seed,
        "n_samples": n_samples,
    }
    lr_bundle = {
        "model_type": "LogisticRegression",
        "model": lr,
        "scaler": scaler,
        "feature_names": feature_names,
        "classes": ACTION_CLASSES,
        "version": BUNDLE_VERSION,
        "accuracy": metrics["logistic_regression"]["accuracy"],
        "macro_f1": metrics["logistic_regression"]["macro_f1"],
        "seed": seed,
        "n_samples": n_samples,
    }
    _persist_bundle(rf_bundle, rf_path)
    _persist_bundle(lr_bundle, lr_path)

    # Deactivate previous versions and register the new ones.
    session.query(MLModelVersion).update({MLModelVersion.is_active: False})  # type: ignore[attr-defined]
    rf_row = MLModelVersion(
        model_type="RandomForestClassifier",
        version=BUNDLE_VERSION,
        file_path=str(rf_path),
        feature_names=feature_names,
        classes=ACTION_CLASSES,
        metrics=metrics["random_forest"],
        n_samples=n_samples,
        seed=seed,
        is_active=True,
        created_by_user_id=triggered_by_user_id,
    )
    lr_row = MLModelVersion(
        model_type="LogisticRegression",
        version=BUNDLE_VERSION,
        file_path=str(lr_path),
        feature_names=feature_names,
        classes=ACTION_CLASSES,
        metrics=metrics["logistic_regression"],
        n_samples=n_samples,
        seed=seed,
        is_active=False,
        created_by_user_id=triggered_by_user_id,
    )
    session.add_all([rf_row, lr_row])
    session.flush()

    logger.info(
        "Trained ML models (rf_accuracy=%s, lr_accuracy=%s).",
        metrics["random_forest"]["accuracy"], metrics["logistic_regression"]["accuracy"],
    )
    return {
        "metrics": metrics,
        "model_version_ids": [str(rf_row.id), str(lr_row.id)],
        "random_forest": rf_bundle,
        "logistic_regression": lr_bundle,
    }
