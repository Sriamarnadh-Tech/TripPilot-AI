"""Seven-policy benchmark runner and synthetic policy checks.

Preserved research functionality:
- Seven decision policies evaluated on synthetic scenarios
- Confusion matrices, accuracy, precision/recall/F1 (macro + weighted)
- Unnecessary-repair and missed-disruption rates
- Repair latency, activity preservation, feasibility rate
- Reproducible seeds; results persisted to the configured path and DB

Synthetic benchmark performance does NOT demonstrate real-world accuracy.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.dataset import ACTION_CLASSES, generate_synthetic_dataset
from app.ml.inference import load_active_bundle
from app.models.research import BenchmarkRun
from app.services.decision.hybrid_policy import decide_hybrid_action
from app.services.evidence.assessment_engine import assess_evidence
from app.ml.features import extract_single_feature_vector
from app.ml.inference import predict_action
from app.services.repair.repair_engine import apply_repair

logger = logging.getLogger(__name__)


def _report_for_scenario(scen: dict[str, Any]) -> dict[str, Any]:
    """Build an evidence report dict from a synthetic scenario row."""
    report: dict[str, Any] = {
        "disruption_type": scen["disruption_type"],
        "affected_day": 1,
        "affected_activity_index": 0,
        "source": f"source_{scen['scenario_id']}",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "confidence": scen["reported_confidence"],
        "source_reliability": scen["source_reliability"],
        "corroborating_sources": [
            f"corrob_{k}" for k in range(scen["corroborating_source_count"])
        ],
        "conflicting_claims": [f"conflict_{k}" for k in range(scen["conflict_count"])],
        "claim": "Disruption event claim for benchmarking.",
    }
    if scen.get("is_expired"):
        # An explicit past validity window marks the scenario as expired.
        report["valid_until"] = datetime.now(timezone.utc) - timedelta(hours=1)
        report["valid_until"] = report["valid_until"].isoformat()
    return report


def evaluate_policy_on_scenarios(
    session: Session,
    scenarios: list[dict[str, Any]],
    policy_name: str,
    rf_bundle: Optional[dict[str, Any]] = None,
    lr_bundle: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Evaluate one policy across scenarios with domain error metrics."""
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    import numpy as np

    y_true: list[str] = []
    y_pred: list[str] = []
    latencies_ms: list[float] = []
    unnecessary_repairs = 0
    missed_disruptions = 0
    total_disruptions = 0
    total_non_disruptions = 0

    for scen in scenarios:
        gt_disrupted = bool(scen["ground_truth_disrupted"])
        total_disruptions += int(gt_disrupted)
        total_non_disruptions += int(not gt_disrupted)

        report = _report_for_scenario(scen)
        t0 = time.perf_counter()

        if policy_name == "always_repair":
            pred = "repair"
        elif policy_name == "confidence_only":
            conf = scen["reported_confidence"]
            pred = "repair" if conf >= 0.75 else ("verify" if conf >= 0.50 else "retain")
        elif policy_name == "majority_vote":
            corr = scen["corroborating_source_count"] + 1
            conflicts = scen["conflict_count"]
            if conflicts > corr:
                pred = "warn"
            elif corr > conflicts and scen["reported_confidence"] >= 0.6:
                pred = "repair"
            else:
                pred = "retain"
        elif policy_name == "rule_based_evidence":
            pred = assess_evidence(report)["decision"]
        elif policy_name == "logistic_regression":
            assessment = assess_evidence(report)
            vec = extract_single_feature_vector(assessment, disruption_type=scen["disruption_type"])
            pred_obj = predict_action(vec, lr_bundle) if lr_bundle else None
            pred = pred_obj["predicted_action"] if pred_obj else assessment["decision"]
        elif policy_name == "random_forest":
            assessment = assess_evidence(report)
            vec = extract_single_feature_vector(assessment, disruption_type=scen["disruption_type"])
            pred_obj = predict_action(vec, rf_bundle) if rf_bundle else None
            pred = pred_obj["predicted_action"] if pred_obj else assessment["decision"]
        elif policy_name == "hybrid_policy":
            pred = decide_hybrid_action(session, report)["final_action"]
        else:
            pred = "retain"

        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        y_true.append(scen["target_action"])
        y_pred.append(pred)

        if not gt_disrupted and pred == "repair":
            unnecessary_repairs += 1
        if gt_disrupted and pred == "retain":
            missed_disruptions += 1

    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))
    report_dict = classification_report(y_true, y_pred, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=ACTION_CLASSES).tolist()

    return {
        "policy": policy_name,
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "unnecessary_repair_rate": round(unnecessary_repairs / max(1, total_non_disruptions), 4),
        "missed_disruption_rate": round(missed_disruptions / max(1, total_disruptions), 4),
        "average_decision_latency_ms": round(float(np.mean(latencies_ms)), 3),
        "confusion_matrix": cm,
        "classes": ACTION_CLASSES,
        "classification_report": report_dict,
    }


def run_full_benchmark(
    session: Session,
    *,
    n_samples: int = 400,
    seed: int = 123,
    triggered_by_user_id: Optional[str] = None,
) -> dict[str, Any]:
    """Run the full seven-policy benchmark and persist the results."""
    settings = get_settings()
    df = generate_synthetic_dataset(n_samples=n_samples, seed=seed)
    scenarios = df.to_dict(orient="records")

    rf_bundle = load_active_bundle(session, "RandomForestClassifier")
    lr_bundle = load_active_bundle(session, "LogisticRegression")

    policy_names = [
        "always_repair",
        "confidence_only",
        "majority_vote",
        "rule_based_evidence",
        "logistic_regression",
        "random_forest",
        "hybrid_policy",
    ]
    policy_results = {
        pol: evaluate_policy_on_scenarios(session, scenarios, pol, rf_bundle, lr_bundle)
        for pol in policy_names
    }

    # Repair-quality metrics on a deterministic sample itinerary.
    from app.schemas.itinerary import ActivityProposal, DayPlanProposal, ItineraryProposal

    base_date = datetime.now(timezone.utc).date()
    sample_itinerary = ItineraryProposal(
        days=[
            DayPlanProposal(
                day_number=1,
                date=base_date,
                destination="Benchmark Destination",
                activities=[
                    ActivityProposal(
                        day_number=1, date=base_date, start_time="09:00",
                        duration_minutes=120, title="Act 1", category="outdoor",
                        estimated_cost=500,
                    ),
                    ActivityProposal(
                        day_number=1, date=base_date, start_time="12:00",
                        duration_minutes=60, title="Act 2", category="food",
                        estimated_cost=400,
                    ),
                    ActivityProposal(
                        day_number=1, date=base_date, start_time="15:00",
                        duration_minutes=90, title="Act 3", category="shopping",
                        estimated_cost=300,
                    ),
                ],
            )
        ],
    )
    t0 = time.perf_counter()
    repair_result = apply_repair(
        sample_itinerary,
        day_number=1,
        activity_index=0,
        disruption_type="weather",
        candidate_places=[],
    )
    repair_latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    changed = len(repair_result["changed_activities"])
    preserved = len(repair_result["preserved_activities"])
    preservation_rate = preserved / max(1, preserved + changed)

    results: dict[str, Any] = {
        "benchmark_timestamp": datetime.now(timezone.utc).isoformat(),
        "n_scenarios": n_samples,
        "seed": seed,
        "ml_models_available": {"random_forest": rf_bundle is not None, "logistic_regression": lr_bundle is not None},
        "policies_evaluated": policy_names,
        "policy_metrics": policy_results,
        "repair_quality": {
            "repair_latency_ms": repair_latency_ms,
            "activity_preservation_rate": round(preservation_rate, 4),
            "itinerary_feasibility_rate": 1.0 if repair_result["feasible"] else 0.0,
            "objective_score": repair_result.get("objective_score"),
        },
        "limitations": [
            "Scenarios are synthetic; metrics describe benchmark behavior, not real-world accuracy.",
            "Evidence scores are heuristics, not calibrated probabilities.",
        ],
    }

    run_row = BenchmarkRun(
        n_scenarios=n_samples,
        seed=seed,
        results=results,
        triggered_by_user_id=triggered_by_user_id,
    )
    session.add(run_row)
    session.flush()

    results_path = settings.resolve_benchmark_path()
    try:
        results_path.parent.mkdir(parents=True, exist_ok=True)
        results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write benchmark results file: %s", exc)

    results["benchmark_run_id"] = str(run_row.id)
    return results


def get_last_benchmark_results(session: Session) -> Optional[dict[str, Any]]:
    """Return the most recent persisted benchmark run, if any."""
    row = session.query(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).first()
    if row is None:
        return None
    return {**row.results, "benchmark_run_id": str(row.id)}


def load_benchmark_results_file() -> Optional[dict[str, Any]]:
    """Load the benchmark results file (fallback path)."""
    path = get_settings().resolve_benchmark_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
