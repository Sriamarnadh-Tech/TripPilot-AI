"""FastAPI dependency-injection helpers: DB session, current user, ownership."""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, ForbiddenError, NotFoundError
from app.core.security import decode_access_token
from app.core.uuid_utils import parse_uuid
from app.db.database import get_db
from app.models.trip import Trip
from app.models.user import User

_bearer_scheme = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_db)]


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: SessionDep,
) -> User:
    """Resolve the authenticated user from a Bearer JWT access token."""
    if credentials is None or not credentials.credentials:
        raise AuthorizationError("Authentication required. Provide a Bearer token.")
    settings = get_settings()
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except jwt.ExpiredSignatureError as exc:
        raise AuthorizationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthorizationError("Invalid access token.") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise AuthorizationError("Invalid access token payload.")

    user_uuid = parse_uuid(user_id)
    if user_uuid is None:
        raise AuthorizationError("Invalid access token payload.")

    user = session.get(User, user_uuid)
    if user is None or not user.is_active:
        raise AuthorizationError("Account is not available.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_owned_trip(trip_id: str, session: Session, user: User) -> Trip:
    """Load a trip enforcing user ownership.

    Raises:
        NotFoundError: the trip does not exist or belongs to another user
            (404 on both, to avoid resource enumeration).
    """
    trip = session.get(Trip, trip_id)
    if trip is None or trip.user_id != user.id:
        raise NotFoundError("Trip not found.")
    return trip


TripOwnershipChecker = get_owned_trip
