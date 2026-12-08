"""Pydantic v2 API schemas."""

from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
    RefreshRequest,
    ActivationRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
    GoogleAuthorizeResponse,
)
from app.schemas.user import UserOut
from app.schemas.trip import (
    TripCreate,
    TripUpdate,
    TripOut,
    TripPreferenceOut,
    TripPreferenceIn,
)
from app.schemas.place import PlaceOut, DiscoveryResponse, GeocodeResponse
from app.schemas.itinerary import (
    ActivityOut,
    DayPlanOut,
    ItineraryOut,
    ItineraryProposal,
    ValidationReport,
)
from app.schemas.disruption import (
    EvidenceInput,
    DisruptionSubmitRequest,
    DisruptionReportOut,
)
from app.schemas.evidence import EvidenceAssessmentOut
from app.schemas.decision import DecisionRecordOut, HybridDecisionOut
from app.schemas.repair import (
    RepairProposalOut,
    RepairChangeOut,
    AcceptProposalRequest,
    RejectProposalRequest,
)
from app.schemas.agent import (
    AgentWorkflowOut,
    AgentExecutionOut,
    TripUnderstandingRequest,
    PlanningWorkflowRequest,
)
from app.schemas.feedback import FeedbackCreate, FeedbackOut
from app.schemas.research import BenchmarkRunRequest, TrainingResponse

__all__ = [name for name in dir() if not name.startswith("_")]
