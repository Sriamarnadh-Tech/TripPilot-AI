
"""
Application entry point for Trip Pilot AI.

Initializes the FastAPI application, configures centralized logging,
manages database startup and shutdown, and registers API routes.
"""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.database import (
    dispose_database,
    initialize_database,
    verify_database_connection,
)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manage application startup and shutdown operations.

    Startup:
        1. Load and validate application settings.
        2. Configure centralized logging.
        3. Initialize the database engine.
        4. Verify database connectivity.

    Shutdown:
        1. Dispose of the database engine.

    Args:
        application: FastAPI application instance.

    Yields:
        None: Control to the running application.

    Raises:
        Exception: If application initialization fails.
    """

    settings = get_settings()

    configure_logging(
        log_level=settings.log_level,
        log_file_path=settings.log_file_path,
        max_bytes=settings.log_max_bytes,
        backup_count=settings.log_backup_count,
    )

    initialize_database(settings=settings)

    try:
        verify_database_connection()

        application.state.settings = settings

        yield

    finally:
        dispose_database()


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

app.include_router(
    api_router,
    prefix=settings.api_v1_prefix,
)


@app.get(
    "/health",
    tags=["Health"],
    summary="Application health check",
)
async def health_check() -> dict[str, str]:
    """
    Return the application health status.

    Returns:
        dict[str, str]: Application health information.
    """

    return {
        "status": "healthy",
        "application": settings.app_name,
    }
