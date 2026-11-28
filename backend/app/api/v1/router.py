
"""
Central API router for Trip Pilot AI.

Combines all version 1 endpoint routers into a single API router.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import auth


api_router = APIRouter()

api_router.include_router(auth.router)
