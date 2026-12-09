"""Centralized application configuration.

Every operational value is supplied through environment variables (optionally
via a `.env` file). Security-sensitive values (`SECRET_KEY`, `DATABASE_URL`)
have **no** defaults: the application refuses to start and reports exactly
which configuration is missing.

Genuine business logic (algorithms, validation rules, type definitions) stays
in Python code; policy parameters and thresholds are exposed as configuration
fields documented in `.env.example`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

ENVIRONMENT_VALUES = Literal["development", "testing", "staging", "production"]


class Settings(BaseSettings):
    """Trip Pilot AI settings loaded from the environment.

    Values are grouped by concern. Fields marked "required" must be provided
    through the environment or the process fails fast at startup.
    """

    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    app_name: str = "Trip Pilot AI"
    app_version: str = "3.0.0"
    environment: ENVIRONMENT_VALUES = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENVIRONMENT", "ENVIRONMENT", "APP_ENV"),
    )
    debug: bool = Field(
        default=False,
        validation_alias=AliasChoices("APP_DEBUG", "DEBUG"),
    )
    api_prefix: str = Field(
        default="/api/v1",
        validation_alias=AliasChoices("APP_API_PREFIX", "API_PREFIX", "API_V1_PREFIX"),
    )
    cors_origins: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("APP_CORS_ORIGINS", "CORS_ORIGINS"),
    )

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    log_level: str = "INFO"
    log_format: Literal["text", "json"] = "text"
    log_file: Optional[Path] = Field(
        default=None,
        validation_alias=AliasChoices("LOG_FILE", "LOG_FILE_PATH"),
    )
    log_max_bytes: int = Field(default=10_485_760, ge=1024)
    log_backup_count: int = Field(default=5, ge=0)

    # ------------------------------------------------------------------
    # Database (required URL)
    # ------------------------------------------------------------------
    database_url: str  # required, no default
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    db_pool_timeout_seconds: int = Field(default=30, ge=1)
    db_echo: bool = False

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------
    secret_key: str = Field(
        validation_alias=AliasChoices("SECRET_KEY", "JWT_SECRET_KEY"),
    )  # required, no default
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1)
    refresh_token_expire_days: int = Field(default=14, ge=1)
    reset_token_expire_minutes: int = Field(default=30, ge=1)
    password_hash_time_cost: int = Field(
        default=3,
        ge=1,
        validation_alias=AliasChoices("PASSWORD_HASH_TIME_COST", "ARGON2_TIME_COST"),
    )
    password_hash_memory_cost: int = Field(
        default=65536,
        ge=1024,
        validation_alias=AliasChoices("PASSWORD_HASH_MEMORY_COST", "ARGON2_MEMORY_COST"),
    )
    password_hash_parallelism: int = Field(
        default=4,
        ge=1,
        validation_alias=AliasChoices("PASSWORD_HASH_PARALLELISM", "ARGON2_PARALLELISM"),
    )
    account_activation_required: bool = False

    google_oauth_client_id: Optional[str] = None
    google_oauth_client_secret: Optional[str] = None
    google_oauth_redirect_uri: Optional[str] = None

    # ------------------------------------------------------------------
    # Redis / cache
    # ------------------------------------------------------------------
    redis_url: Optional[str] = None
    cache_default_ttl_seconds: int = Field(default=900, ge=1)
    discovery_cache_ttl_seconds: int = Field(default=86400, ge=1)
    weather_cache_ttl_seconds: int = Field(default=1800, ge=1)
    routing_cache_ttl_seconds: int = Field(default=3600, ge=1)

    # ------------------------------------------------------------------
    # External HTTP providers
    # ------------------------------------------------------------------
    http_timeout_seconds: float = Field(default=10.0, gt=0)
    http_max_retries: int = Field(default=2, ge=0, le=5)

    places_provider: Literal["overpass", "geoapify", "olamaps"] = "overpass"
    geocoding_provider: Literal["nominatim", "open_meteo", "olamaps"] = "nominatim"
    weather_provider: Literal["open_meteo"] = "open_meteo"
    routing_provider: Literal["osrm", "haversine"] = "osrm"

    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_rate_limit_seconds: float = Field(default=1.1, ge=0)
    overpass_base_url: str = "https://overpass-api.de/api/interpreter"
    overpass_rate_limit_seconds: float = Field(default=2.0, ge=0)
    osrm_base_url: str = "https://router.project-osrm.org"
    osrm_rate_limit_seconds: float = Field(default=0.5, ge=0)
    open_meteo_geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_rate_limit_seconds: float = Field(default=0.2, ge=0)
    geoapify_api_key: Optional[str] = None
    geoapify_base_url: str = "https://api.geoapify.com/v2/places"
    geoapify_rate_limit_seconds: float = Field(default=0.2, ge=0)
    ola_maps_api_key: Optional[str] = None
    ola_maps_base_url: str = "https://api.olamaps.io"
    ola_maps_rate_limit_seconds: float = Field(default=0.05, ge=0)
    osm_contact_email: Optional[str] = None

    # ------------------------------------------------------------------
    # Place discovery limits
    # ------------------------------------------------------------------
    discovery_max_radius_m: int = Field(default=50000, ge=100)
    discovery_default_radius_m: int = Field(default=7000, ge=100)
    discovery_max_limit: int = Field(default=50, ge=1)
    discovery_candidate_multiplier: int = Field(default=5, ge=1)
    discovery_duplicate_distance_km: float = Field(default=0.15, gt=0)
    discovery_max_same_attraction_type: int = Field(default=2, ge=1)
    discovery_max_same_cuisine: int = Field(default=3, ge=1)

    # ------------------------------------------------------------------
    # Itinerary planning
    # ------------------------------------------------------------------
    planning_slot_times: list[str] = Field(default_factory=lambda: ["09:00", "12:00", "16:00"])
    planning_slot_durations_minutes: list[int] = Field(default_factory=lambda: [120, 90, 120])
    planning_costs_budget_friendly: list[float] = Field(default_factory=lambda: [250.0, 350.0, 250.0])
    planning_costs_balanced: list[float] = Field(default_factory=lambda: [600.0, 800.0, 600.0])
    planning_costs_comfort: list[float] = Field(default_factory=lambda: [1200.0, 1600.0, 1200.0])
    trip_max_days: int = Field(default=31, ge=1)
    budget_min_activity_cost: float = Field(default=100.0, ge=0)

    # ------------------------------------------------------------------
    # Evidence assessment policy
    # ------------------------------------------------------------------
    evidence_repair_threshold: float = Field(default=0.75, ge=0, le=1)
    evidence_verify_threshold: float = Field(default=0.45, ge=0, le=1)
    evidence_weight_confidence: float = Field(default=0.25, ge=0, le=1)
    evidence_weight_source_reliability: float = Field(default=0.25, ge=0, le=1)
    evidence_weight_freshness: float = Field(default=0.20, ge=0, le=1)
    evidence_weight_corroboration: float = Field(default=0.15, ge=0, le=1)
    evidence_weight_location_relevance: float = Field(default=0.15, ge=0, le=1)
    evidence_corroboration_saturation: int = Field(default=2, ge=1)
    evidence_half_life_weather: float = Field(default=4.0, gt=0)
    evidence_half_life_closure: float = Field(default=12.0, gt=0)
    evidence_half_life_reopening: float = Field(default=6.0, gt=0)
    evidence_half_life_transport: float = Field(default=3.0, gt=0)
    evidence_half_life_road_accessibility: float = Field(default=8.0, gt=0)
    evidence_half_life_schedule_change: float = Field(default=24.0, gt=0)
    evidence_half_life_budget_change: float = Field(default=48.0, gt=0)
    evidence_half_life_default: float = Field(default=6.0, gt=0)

    # ------------------------------------------------------------------
    # Verification engine
    # ------------------------------------------------------------------
    verification_max_loops: int = Field(default=2, ge=0)
    verification_allow_simulated_adapters: bool = False

    # ------------------------------------------------------------------
    # LLM agents
    # ------------------------------------------------------------------
    ollama_base_url: str = "http://localhost:11434"
    llm_model: Optional[str] = None
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_timeout_seconds: float = Field(default=120.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0)
    agent_max_iterations: int = Field(default=40, ge=1)
    agent_max_validation_retries: int = Field(default=2, ge=0)

    # ------------------------------------------------------------------
    # Minimal-change repair policy
    # ------------------------------------------------------------------
    repair_weight_change_cost: float = Field(default=1.0, ge=0)
    repair_weight_preference: float = Field(default=0.5, ge=0)
    repair_weight_travel: float = Field(default=0.3, ge=0)
    repair_weight_budget: float = Field(default=0.8, ge=0)

    # ------------------------------------------------------------------
    # Machine learning / research
    # ------------------------------------------------------------------
    ml_model_dir: Path = Path("./app/ml_models_storage")
    ml_default_seed: int = Field(default=42, ge=0)
    ml_default_samples: int = Field(default=1200, ge=10)
    ml_rf_estimators: int = Field(default=100, ge=1)
    ml_rf_max_depth: int = Field(default=8, ge=1)
    ml_test_size: float = Field(default=0.25, gt=0, lt=1)
    benchmark_results_path: Path = Path("./benchmark_results.json")
    evaluation_results_path: Path = Path("./evaluation_results.json")

    # ------------------------------------------------------------------
    # Derived helpers
    # ------------------------------------------------------------------

    @property
    def oauth_configured(self) -> bool:
        """Return True when Google OAuth credentials are fully configured."""
        return bool(
            self.google_oauth_client_id
            and self.google_oauth_client_secret
            and self.google_oauth_redirect_uri
        )

    @property
    def llm_configured(self) -> bool:
        """Return True when a local LLM model identifier is configured."""
        return bool(self.llm_model and self.llm_model.strip())

    @property
    def feature_weights(self) -> dict[str, float]:
        """Evidence feature weights as a dictionary keyed by component."""
        return {
            "confidence": self.evidence_weight_confidence,
            "source_reliability": self.evidence_weight_source_reliability,
            "freshness": self.evidence_weight_freshness,
            "corroboration": self.evidence_weight_corroboration,
            "location_relevance": self.evidence_weight_location_relevance,
        }

    @property
    def event_half_lives(self) -> dict[str, float]:
        """Freshness half-life (hours) per disruption event type."""
        return {
            "weather": self.evidence_half_life_weather,
            "closure": self.evidence_half_life_closure,
            "reopening": self.evidence_half_life_reopening,
            "transport": self.evidence_half_life_transport,
            "road_accessibility": self.evidence_half_life_road_accessibility,
            "schedule_change": self.evidence_half_life_schedule_change,
            "budget_change": self.evidence_half_life_budget_change,
            "default": self.evidence_half_life_default,
        }

    @property
    def repair_weights(self) -> dict[str, float]:
        """Objective J weights for the minimal-change repair optimizer."""
        return {
            "change_cost": self.repair_weight_change_cost,
            "preference_penalty": self.repair_weight_preference,
            "travel_penalty": self.repair_weight_travel,
            "budget_penalty": self.repair_weight_budget,
        }

    def planning_costs_for_style(self, style: str) -> list[float]:
        """Return the per-slot estimated activity costs for a travel style."""
        mapping = {
            "budget_friendly": self.planning_costs_budget_friendly,
            "budget-friendly": self.planning_costs_budget_friendly,
            "balanced": self.planning_costs_balanced,
            "comfort": self.planning_costs_comfort,
        }
        return list(mapping.get(style.strip().casefold(), self.planning_costs_balanced))

    @property
    def osm_user_agent(self) -> str:
        """Identifying User-Agent required by the Nominatim usage policy."""
        ua = f"{self.app_name.replace(' ', '')}/{self.app_version}"
        if self.osm_contact_email:
            ua = f"{ua} ({self.osm_contact_email})"
        return ua

    def resolve_log_file(self) -> Optional[Path]:
        """Resolve the configured log file path relative to the backend root."""
        if not self.log_file:
            return None
        path = Path(self.log_file)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    def resolve_model_dir(self) -> Path:
        """Resolve the ML model storage directory to an absolute path."""
        path = Path(self.ml_model_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    def resolve_benchmark_path(self) -> Path:
        """Resolve the benchmark results file to an absolute path."""
        path = Path(self.benchmark_results_path)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    def resolve_evaluation_path(self) -> Path:
        """Resolve the evaluation results file to an absolute path."""
        path = Path(self.evaluation_results_path)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    @model_validator(mode="after")
    def _validate_policy_consistency(self) -> "Settings":
        """Cross-check configuration consistency at load time."""
        if self.evidence_verify_threshold >= self.evidence_repair_threshold:
            raise ValueError(
                "EVIDENCE_VERIFY_THRESHOLD must be lower than EVIDENCE_REPAIR_THRESHOLD."
            )
        total_weight = sum(self.feature_weights.values())
        if abs(total_weight - 1.0) > 0.01:
            raise ValueError(
                "Evidence feature weights must sum to 1.0 "
                f"(current sum: {total_weight:.4f})."
            )
        if len(self.planning_slot_times) != len(self.planning_slot_durations_minutes):
            raise ValueError(
                "PLANNING_SLOT_TIMES and PLANNING_SLOT_DURATIONS_MINUTES must have "
                "the same number of entries."
            )
        if self.places_provider == "geoapify" and not self.geoapify_api_key:
            raise ValueError(
                "PLACES_PROVIDER is set to 'geoapify' but GEOAPIFY_API_KEY is missing."
            )
        if (self.places_provider == "olamaps" or self.geocoding_provider == "olamaps") and not self.ola_maps_api_key:
            raise ValueError(
                "OLA_MAPS_API_KEY is required when PLACES_PROVIDER or GEOCODING_PROVIDER is 'olamaps'."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance.

    Raises:
        pydantic.ValidationError: when required configuration values are
            missing. The error lists every missing field by name.
    """
    return Settings()  # type: ignore[call-arg]
