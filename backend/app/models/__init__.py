"""SQLAlchemy ORM models.

Import this package to register every model with the declarative base
before running migrations or creating tables.
"""

from app.models.user import User
from app.models.refresh_token import RefreshToken
from app.models.password_reset_token import PasswordResetToken
from app.models.trip import Trip, TripPreference
from app.models.place import Place
from app.models.itinerary import Itinerary, ItineraryActivity
from app.models.itinerary_revision import ItineraryRevision
from app.models.disruption import DisruptionReport
from app.models.evidence import EvidenceSource, EvidenceAssessment
from app.models.verification import VerificationRun, VerificationSource
from app.models.decision import DecisionRecord
from app.models.repair_proposal import RepairProposal, RepairChange
from app.models.agent_execution import AgentWorkflow, AgentExecution
from app.models.feedback import UserFeedback
from app.models.research import MLModelVersion, BenchmarkRun

__all__ = [
    "User",
    "RefreshToken",
    "PasswordResetToken",
    "Trip",
    "TripPreference",
    "Place",
    "Itinerary",
    "ItineraryActivity",
    "ItineraryRevision",
    "DisruptionReport",
    "EvidenceSource",
    "EvidenceAssessment",
    "VerificationRun",
    "VerificationSource",
    "DecisionRecord",
    "RepairProposal",
    "RepairChange",
    "AgentWorkflow",
    "AgentExecution",
    "UserFeedback",
    "MLModelVersion",
    "BenchmarkRun",
]
