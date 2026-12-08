"""Research endpoints: benchmarks, training, synthetic policy checks.

Research functionality is separated from user-facing APIs: these endpoints
only expose the evaluation/training operations, never run training at startup,
and always state that synthetic metrics do not demonstrate real-world accuracy.
"""

from __future__ import annotations

import json

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, SessionDep
from app.ml import benchmarking, evaluation
from app.ml.inference import reset_bundle_cache
from app.ml.training import train_and_evaluate_models
from app.schemas.research import BenchmarkRunRequest, BenchmarkResponse, TrainingRequest, TrainingResponse

router = APIRouter(prefix="/research", tags=["research"])


@router.get("/benchmarks", response_model=BenchmarkResponse)
def get_benchmarks(session: SessionDep, user: CurrentUser) -> BenchmarkResponse:
    """Return the most recent benchmark results (DB first, then file)."""
    results = benchmarking.get_last_benchmark_results(session)
    if results is None:
        results = benchmarking.load_benchmark_results_file()
    return BenchmarkResponse(results=results or {"message": "No benchmark has been run yet."})


@router.post("/benchmarks/run", response_model=BenchmarkResponse)
def run_benchmark(
    payload: BenchmarkRunRequest,
    session: SessionDep,
    user: CurrentUser,
) -> BenchmarkResponse:
    """Run the reproducible seven-policy benchmark on synthetic scenarios."""
    results = benchmarking.run_full_benchmark(
        session,
        n_samples=payload.n_scenarios,
        seed=payload.seed,
        triggered_by_user_id=str(user.id),
    )
    return BenchmarkResponse(results=results, benchmark_run_id=results.get("benchmark_run_id"))


@router.post("/train", response_model=TrainingResponse)
def train_models(
    payload: TrainingRequest,
    session: SessionDep,
    user: CurrentUser,
) -> TrainingResponse:
    """Train decision models explicitly (never runs at startup)."""
    result = train_and_evaluate_models(
        session,
        n_samples=payload.n_samples,
        seed=payload.seed,
        triggered_by_user_id=str(user.id),
    )
    reset_bundle_cache()
    return TrainingResponse(
        metrics=result["metrics"],
        model_version_ids=result["model_version_ids"],
    )


@router.post("/evaluation/run")
def run_policy_evaluation(session: SessionDep, user: CurrentUser) -> dict:
    """Run the eight handcrafted synthetic policy checks."""
    output = evaluation.run()
    return output


@router.get("/evaluation")
def get_policy_evaluation(session: SessionDep, user: CurrentUser) -> dict:
    """Return the last saved synthetic policy evaluation report (if any)."""
    path = get_settings().resolve_evaluation_path()
    if not path.exists():
        return {"message": "No evaluation report found. POST /research/evaluation/run first."}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"message": "Evaluation report file exists but could not be parsed."}
