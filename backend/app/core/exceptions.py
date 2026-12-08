"""Application-specific exceptions and consistent error payloads.

Services raise these exceptions; a single FastAPI exception handler converts
them into the uniform error response shape consumed by the frontend.
"""

from __future__ import annotations

from typing import Any, Optional


class TripPilotError(Exception):
    """Base class for all application errors."""

    status_code = 500
    error_code = "internal_error"

    def __init__(self, message: str, *, details: Optional[Any] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

    def to_payload(self) -> dict[str, Any]:
        """Return the uniform error response body."""
        payload: dict[str, Any] = {
            "error": self.error_code,
            "message": self.message,
        }
        if self.details is not None:
            payload["details"] = self.details
        return payload


class ValidationError(TripPilotError):
    """Request or domain validation failure (HTTP 422)."""

    status_code = 422
    error_code = "validation_error"


class NotFoundError(TripPilotError):
    """Requested resource does not exist or is not owned by the caller (HTTP 404)."""

    status_code = 404
    error_code = "not_found"


class AuthorizationError(TripPilotError):
    """Caller lacks credentials or permission (HTTP 401)."""

    status_code = 401
    error_code = "unauthorized"


class ForbiddenError(TripPilotError):
    """Caller is authenticated but not allowed to perform the action (HTTP 403)."""

    status_code = 403
    error_code = "forbidden"


class ConflictError(TripPilotError):
    """State conflict such as a stale revision or duplicate resource (HTTP 409)."""

    status_code = 409
    error_code = "conflict"


class ProviderUnavailableError(TripPilotError):
    """An external data provider could not be reached (HTTP 503)."""

    status_code = 503
    error_code = "provider_unavailable"

    def __init__(self, provider: str, message: str, *, details: Optional[Any] = None) -> None:
        super().__init__(message, details=details)
        self.provider = provider


class LLMUnavailableError(TripPilotError):
    """The configured LLM is not reachable or no model is configured."""

    status_code = 503
    error_code = "llm_unavailable"


class AgentExecutionError(TripPilotError):
    """An agent failed to produce a valid structured result."""

    status_code = 500
    error_code = "agent_execution_error"


class InfeasibleRepairError(TripPilotError):
    """A proposed repair failed deterministic validation (HTTP 422)."""

    status_code = 422
    error_code = "infeasible_repair"


class StaleRevisionError(ConflictError):
    """A proposal or commit references an outdated revision number."""

    error_code = "stale_revision"
