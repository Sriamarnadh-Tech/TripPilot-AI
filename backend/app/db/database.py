
"""
Database connection and session management for Trip Pilot AI.

Initializes the SQLAlchemy engine explicitly during application startup.
Provides database sessions and connection verification.
"""

import logging
from threading import RLock
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base

# Importing the models registers their tables on Base.metadata so
# that table creation and future migrations can discover them.
from app.models import (  # noqa: F401
    password_reset_token,
    refresh_token,
    user,
)


logger = logging.getLogger("trip_pilot_ai.database")

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_engine_lock = RLock()


def initialize_database(settings: Settings | None = None) -> None:
    """
    Initialize the database engine and session factory.

    Args:
        settings: Application settings. Loads configured settings
            when no settings object is provided.

    Raises:
        RuntimeError: If database initialization fails.
    """

    global _engine, _session_factory

    with _engine_lock:
        if _engine is not None:
            return

        application_settings = settings or get_settings()

        try:
            engine = create_engine(
                application_settings.database_url,
                pool_pre_ping=True,
            )

            session_factory = sessionmaker(
                bind=engine,
                autoflush=False,
                expire_on_commit=False,
            )

            _engine = engine
            _session_factory = session_factory

            # create_all only issues DDL for missing tables, so it is
            # safe to call on every startup until Alembic is introduced.
            Base.metadata.create_all(bind=engine)

            logger.info(
                "Database engine initialized and tables verified."
            )

        except Exception:
            logger.exception("Database initialization failed.")
            raise


def get_database_engine() -> Engine:
    """
    Return the initialized SQLAlchemy engine.

    Raises:
        RuntimeError: If the database has not been initialized.
    """

    if _engine is None:
        raise RuntimeError("Database has not been initialized.")

    return _engine


def verify_database_connection() -> None:
    """
    Verify database connectivity using a lightweight SQL query.

    Raises:
        RuntimeError: If the database has not been initialized.
    """

    engine = get_database_engine()

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    logger.info("Database connection verified.")


def get_db() -> Generator[Session, None, None]:
    """
    Provide a database session to a FastAPI dependency.

    Yields:
        Session: Active SQLAlchemy database session.

    Raises:
        RuntimeError: If the database has not been initialized.
    """

    if _session_factory is None:
        raise RuntimeError("Database session factory is not initialized.")

    db = _session_factory()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def dispose_database() -> None:
    """Dispose of the database engine and reset database globals."""

    global _engine, _session_factory

    with _engine_lock:
        if _engine is not None:
            _engine.dispose()

        _engine = None
        _session_factory = None

    logger.info("Database engine disposed.")
    