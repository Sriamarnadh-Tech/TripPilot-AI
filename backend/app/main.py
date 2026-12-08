"""Trip Pilot AI FastAPI application.

Lifecycle:
- Configuration is validated eagerly; missing required values fail startup
  with a precise message.
- Structured logging is configured from settings.
- No ML training happens at startup (research training is explicit).
- External HTTP client and caches are torn down on shutdown.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import TripPilotError
from app.core.logging import configure_logging, correlation_id_var

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Configure logging and clean up shared resources on shutdown."""
    settings = getattr(app.state, "settings", None) or get_settings()
    configure_logging(settings)
    logger.info(
        "Trip Pilot AI starting (environment=%s, version=%s).",
        settings.environment, settings.app_version,
    )
    yield
    from app.integrations.http import close_http_client
    from app.integrations.cache import reset_cache

    await close_http_client()
    reset_cache()
    logger.info("Trip Pilot AI shutdown complete.")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory (also used by tests with overridden settings)."""
    cfg = settings or get_settings()

    app = FastAPI(
        title=cfg.app_name,
        description=(
            "Intelligent travel planning and dynamic itinerary replanning: "
            "real place discovery, agent-orchestrated planning, evidence-aware "
            "disruption handling, minimal-change repair with traveller approval, "
            "and revisioned itinerary management."
        ),
        version=cfg.app_version,
        lifespan=lifespan,
    )
    app.state.settings = cfg

    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        """Attach a correlation ID and log each HTTP request without secrets."""
        cid = request.headers.get("X-Request-ID") or uuid4().hex[:12]
        token = correlation_id_var.set(cid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            logger.exception(
                "HTTP %s %s failed after %.1fms",
                request.method,
                request.url.path,
                duration_ms,
            )
            correlation_id_var.reset(token)
            raise
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-ID"] = cid
        logger.info(
            "HTTP %s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        correlation_id_var.reset(token)
        return response

    app.include_router(_api_router(), prefix=cfg.api_prefix)

    @app.exception_handler(TripPilotError)
    async def app_error_handler(_: Request, exc: TripPilotError) -> JSONResponse:
        """Uniform application error responses."""
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        """FastAPI validation errors mapped to the uniform error shape."""
        from fastapi.encoders import jsonable_encoder

        return JSONResponse(
            status_code=422,
            content={
                "error": "validation_error",
                "message": "Request validation failed.",
                "details": jsonable_encoder(exc.errors()),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        """Log unhandled errors and return a generic 500 (no internals leaked)."""
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "message": "An unexpected error occurred."},
        )

    @app.get("/", tags=["meta"])
    def root() -> dict:
        """Service banner."""
        return {
            "project": cfg.app_name,
            "status": "running",
            "version": cfg.app_version,
            "environment": cfg.environment,
            "docs": "/docs",
            "api_prefix": cfg.api_prefix,
        }

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        """Health check including configuration-relevant availability."""
        db_ready = _check_database(cfg)
        return {
            "status": "healthy" if db_ready else "degraded",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "database": "connected" if db_ready else "unavailable",
            "llm_configured": cfg.llm_configured,
            "policy_version": "3.0.0",
        }

    return app


def _api_router():
    """Import and return the v1 router (deferred to avoid import cycles)."""
    from app.api.v1.router import api_router

    return api_router


def _check_database(cfg: Settings) -> bool:
    """Best-effort DB connectivity probe for the health endpoint."""
    try:
        from sqlalchemy import text

        from app.db.database import get_engine

        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:  # noqa: BLE001 - health must not raise
        logger.warning("Database health check failed: %s", exc)
        return False


app = create_app()
