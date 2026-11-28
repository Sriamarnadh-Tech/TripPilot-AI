
"""
SQLAlchemy declarative base for Trip Pilot AI.

All ORM models inherit from Base so SQLAlchemy can register their
table definitions in a shared metadata collection.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Provide the shared declarative base for all ORM models."""

    pass
