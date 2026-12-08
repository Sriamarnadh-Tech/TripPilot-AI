"""Shared agent machinery: LLM structured-output execution with tracing.

Every agent node routes through :func:`invoke_structured_agent`, which:
1. Validates the LLM is configured and reachable (explicit failure otherwise).
2. Runs the model with a Pydantic structured-output schema.
3. Retries bounded times on validation failures.
4. Records a traced ``AgentExecution`` row (input/output/latency/status).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError as PydanticValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import LLMUnavailableError
from app.integrations.llm import provider as llm_provider
from app.models.agent_execution import AgentExecution, AgentWorkflow, ExecutionStatus

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def utcnow() -> datetime:
    """Return current UTC time."""
    return datetime.now(timezone.utc)


def record_execution(
    session: Session,
    workflow: AgentWorkflow,
    *,
    agent_name: str,
    node_name: str,
    attempt: int,
    status: str,
    input_data: Optional[dict],
    output_data: Optional[dict],
    tool_calls: Optional[list] = None,
    error: Optional[str] = None,
    llm_model: Optional[str] = None,
    latency_ms: Optional[float] = None,
) -> AgentExecution:
    """Persist one agent-execution trace row."""
    started = utcnow()
    execution = AgentExecution(
        workflow_id=workflow.id,
        agent_name=agent_name,
        node_name=node_name,
        attempt=attempt,
        status=status,
        input=input_data,
        output=output_data,
        tool_calls=tool_calls,
        error=error[:2000] if error else None,
        llm_model=llm_model,
        latency_ms=latency_ms,
        started_at=started,
        finished_at=started,
    )
    session.add(execution)
    session.flush()
    return execution


async def invoke_structured_agent(
    session: Session,
    workflow: AgentWorkflow,
    *,
    agent_name: str,
    node_name: str,
    schema: Type[T],
    system_prompt: str,
    human_prompt: str,
    attempt: int = 1,
    input_data: Optional[dict] = None,
) -> T:
    """Invoke the configured LLM and validate its structured output.

    Raises:
        LLMUnavailableError: no model configured or Ollama unreachable.
        AgentExecutionError: the model failed to produce schema-valid output
            within the configured retry limit.
    """
    settings = get_settings()
    started = time.perf_counter()

    if not settings.llm_configured:
        record_execution(
            session, workflow, agent_name=agent_name, node_name=node_name, attempt=attempt,
            status=ExecutionStatus.MODEL_UNAVAILABLE.value, input_data=input_data,
            output_data=None, error="LLM_MODEL is not configured.",
        )
        raise LLMUnavailableError(
            "No LLM model is configured (LLM_MODEL). Agents require a configured "
            "local model; deterministic fallbacks were used where available."
        )

    try:
        model = llm_provider.get_chat_model()
    except (RuntimeError, llm_provider.LLMNotInstalledError) as exc:
        record_execution(
            session, workflow, agent_name=agent_name, node_name=node_name, attempt=attempt,
            status=ExecutionStatus.MODEL_UNAVAILABLE.value, input_data=input_data,
            output_data=None, error=str(exc),
        )
        raise LLMUnavailableError(str(exc)) from exc

    structured_model = model.with_structured_output(schema)
    last_error: Optional[str] = None
    max_attempts = settings.llm_max_retries + 1

    for validation_attempt in range(1, max_attempts + 1):
        try:
            result = await structured_model.ainvoke(
                [
                    ("system", system_prompt),
                    ("human", human_prompt),
                ]
            )
            output = result if isinstance(result, BaseModel) else schema.model_validate(result)
            latency = (time.perf_counter() - started) * 1000.0
            record_execution(
                session, workflow, agent_name=agent_name, node_name=node_name,
                attempt=attempt, status=ExecutionStatus.SUCCESS.value,
                input_data=input_data,
                output_data={"model_dump": output.model_dump(mode="json")},
                llm_model=settings.llm_model, latency_ms=round(latency, 2),
            )
            workflow.llm_used = True
            return output
        except (PydanticValidationError, ValueError) as exc:
            last_error = f"Structured output validation failed: {exc}"
            logger.warning(
                "Agent %s/%s attempt %s: %s", agent_name, node_name, validation_attempt, last_error
            )
        except Exception as exc:  # noqa: BLE001 - network/model errors handled uniformly
            last_error = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "Agent %s/%s attempt %s failed: %s", agent_name, node_name, validation_attempt, last_error
            )

    latency = (time.perf_counter() - started) * 1000.0
    record_execution(
        session, workflow, agent_name=agent_name, node_name=node_name, attempt=attempt,
        status=ExecutionStatus.FAILED.value, input_data=input_data,
        output_data=None, error=last_error, llm_model=settings.llm_model,
        latency_ms=round(latency, 2),
    )
    raise LLMUnavailableError(
        f"Agent '{agent_name}' could not produce valid output after {max_attempts} "
        f"attempt(s): {last_error}"
    )


def trace_append(state: dict[str, Any], step: str, message: str, **details: Any) -> list[dict[str, Any]]:
    """Append a trace entry (helper used by graph nodes)."""
    trace: list[dict[str, Any]] = list(state.get("trace") or [])
    entry: dict[str, Any] = {
        "step": step,
        "timestamp": utcnow().isoformat(),
        "status": details.pop("status", "success"),
        "message": message,
    }
    entry.update(details)
    trace.append(entry)
    return trace
