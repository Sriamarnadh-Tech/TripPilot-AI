"""API v1 router: assembles all endpoint routers."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    agents,
    auth,
    budget,
    disruptions,
    feedback,
    itinerary,
    places,
    repairs,
    research,
    revisions,
    routes,
    trips,
    users,
    verification,
    weather,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(trips.router)
api_router.include_router(itinerary.router)
api_router.include_router(places.router)
api_router.include_router(weather.router)
api_router.include_router(routes.router)
api_router.include_router(disruptions.router)
api_router.include_router(verification.router)
api_router.include_router(repairs.router)
api_router.include_router(revisions.router)
api_router.include_router(budget.router)
api_router.include_router(feedback.router)
api_router.include_router(agents.router)
api_router.include_router(research.router)
