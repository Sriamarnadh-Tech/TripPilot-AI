# Trip Pilot AI — Backend

An intelligent travel planning and dynamic itinerary replanning backend:
agent-orchestrated trip planning over **real OpenStreetMap place data**,
evidence-aware disruption handling, a safety-gated hybrid decision engine,
minimal-change itinerary repair with traveller approval, and transactional
revision management. Designed so a completely new frontend can consume it
through documented REST APIs.

The old frontend, prototype `backend/main.py`, SQLite storage, and Streamlit
are intentionally gone. Nothing here fabricates data: every place, weather
value, route, and verification result carries explicit provenance, and
unavailable providers are reported as unavailable.

---

## 1. Architecture at a glance

```
backend/app/
├── api/v1/endpoints/        # 15 routers: auth, users, trips, itinerary, places,
│                            # weather, routes, disruptions, verification, repairs,
│                            # revisions, budget, feedback, agents, research
├── agents/                  # LangGraph orchestration
│   ├── state.py             #   shared typed workflow state
│   ├── graph.py             #   planning + disruption StateGraphs (conditional
│   │                        #   routing, bounded retries, checkpointing)
│   ├── orchestrator.py      #   workflow lifecycle + DB persistence
│   ├── trip_understanding/  #   Agent 1: NL → structured trip spec
│   ├── destination_research/#   Agent 2: real discovery tools + analysis
│   ├── itinerary_planning/  #   Agent 3: LLM selection over discovered places
│   ├── disruption_analyst/  #   Agent 4: evidence-state analysis
│   └── itinerary_repair/    #   Agent 5: replacement selection (preview only)
├── core/                    # config (Pydantic Settings), security (Argon2id+JWT),
│                            # logging, exceptions, dependencies, UUID utils
├── db/                      # declarative base + engine/session management
├── models/                  # 21 normalized SQLAlchemy 2.x tables
├── schemas/                 # Pydantic v2 API contracts
├── services/                # deterministic domain services (see §3)
├── integrations/            # replaceable provider adapters (OSM, weather, OSRM, LLM)
├── ml/                      # dataset, features, training, inference, benchmarking
└── main.py                  # FastAPI application factory
```

### The two LangGraph workflows

**Initial planning**
`understand → validate_request → research → plan ⇄ validate (bounded retries) → finalize`
Missing essential fields are returned for the traveller to supply — never invented.

**Disruption processing**
`ingest_validate → assess → decide →` branch:
- `retain` → record
- `warn` → notify
- `verify` → nine-stage verification → reassess → decide (bounded loops)
- `repair` → Stage-A candidates → Repair Agent selection → deterministic
  validation → **pending proposal** (human approval via the repairs API)

Every agent node writes a traced `agent_executions` row; every run persists a
resumable `agent_workflows` state snapshot with a LangGraph thread id.

### Deterministic services (never delegated to LLMs)

Budget arithmetic, date/time calculations, overlap detection, opening-hour
compatibility, routing, itinerary feasibility, evidence freshness/scoring,
hard safety rules, revision numbering, transactions, and authorization all
live in `app/services/*` as plain Python. Agents may call them as tools;
agents cannot override failed validation.

---

## 2. Stack

| Concern            | Technology |
|--------------------|------------|
| API                | FastAPI + Pydantic v2, versioned under `/api/v1` |
| Database           | PostgreSQL (primary), SQLAlchemy 2.x, Alembic migrations |
| Auth               | JWT access tokens, Argon2id hashing, refresh-token rotation with reuse detection + family revocation, one-time password-reset tokens, session management, optional Google OAuth |
| Agents             | LangGraph + LangChain, Ollama for local inference (structured outputs) |
| Place discovery    | OpenStreetMap via Overpass API; Nominatim geocoding; optional Geoapify adapter |
| Weather            | Open-Meteo (live forecast, explicit availability) |
| Routing            | OSRM (real road routes) with clearly-labeled haversine approximation fallback |
| Cache              | Redis when configured, in-process TTL cache otherwise |
| ML                 | scikit-learn (Logistic Regression + Random Forest), pandas/NumPy, joblib bundles, versioned in DB |
| Tests              | pytest (unit / integration / API, offline provider fixtures) |

Qdrant is deliberately **not** used: discovery operates on structured
tags/categories, where semantic retrieval adds cost without benefit.

---

## 3. Quick start

### Prerequisites
- Python 3.11+ (tested on 3.13)
- PostgreSQL 14+ running locally
- (Optional) Redis, Ollama with a pulled model

### Setup

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Configure — nothing sensitive is hardcoded:
copy .env.example .env
# Edit .env at minimum: DATABASE_URL and SECRET_KEY
#   SECRET_KEY: python -c "import secrets; print(secrets.urlsafe(48))"

# Create the schema (migrations — no auto table creation):
alembic upgrade head

# Run:
uvicorn app.main:app --reload
# Docs: http://127.0.0.1:8000/docs
```

If required configuration is missing, startup fails with the exact list of
missing keys (`SECRET_KEY`, `DATABASE_URL` have no defaults).

### Docker Compose (PostgreSQL + Redis + backend)

```powershell
# from the repository root
$env:POSTGRES_PASSWORD = "..."
$env:SECRET_KEY = "..."   # python -c "import secrets; print(secrets.urlsafe(48))"
docker compose up --build
```

### Enabling the LLM agents

The agents run against a local Ollama server. Without a configured model,
workflows use their documented deterministic fallbacks and report
`llm_used=false`, `llm/status` reports unavailability — honestly, never
silently.

```powershell
ollama pull llama3.2        # or any model you prefer
# in backend/.env:
LLM_MODEL=llama3.2
OLLAMA_BASE_URL=http://localhost:11434
```

---

## 4. API map (all under `/api/v1`)

| Router | Highlights |
|--------|-----------|
| `auth` | register, login, refresh (rotation + reuse detection), logout, logout-all, activation, Google OAuth when configured; profile get/update/delete, password change, one-time password-reset flow, session list + single-session revoke |
| `users` | me / profile / change-password |
| `trips` | create (deterministic planning, revision 0), list, get, update, archive/delete |
| `itinerary` | current / original / per-revision snapshots |
| `places` | live discovery (Overpass/Geoapify), labeled curated catalog, geocoding |
| `weather` | live Open-Meteo current + forecast; `available=false` when down |
| `routes` | OSRM routing with labeled approximation fallback |
| `disruptions` | submit report → full workflow; list; decision history; standalone assessment |
| `verification` | run the 9-stage workflow; per-run adapter outcomes |
| `repairs` | proposal previews; accept (optimistic concurrency) / reject |
| `revisions` | revision ledger; revision diff; evidence + decision history |
| `budget` | budget update → validated, revisioned cost adjustments; history |
| `feedback` | ratings/comments/corrections, ownership enforced |
| `agents` | trip understanding, agentic initial planning, workflow status + execution traces, LLM status |
| `research` | 7-policy benchmark, model training, synthetic policy checks — separated from user flows, never run at startup |

### End-to-end story

1. `POST /trips` → destination geocoded, real places discovered, itinerary
   generated (provenance on every activity), validated, committed as revision 1.
2. `POST /trips/{id}/disruptions` → report persisted → evidence assessed →
   hybrid decision (rules + ML, safety-gated) → verification when uncertain →
   minimal-change repair proposal (pending).
3. `POST /trips/{id}/repairs/{pid}/accept` → deterministic revalidation →
   transactional new revision (original preserved, ledger appended, stale
   base revisions rejected with 409).

---

## 5. Honest-data policy

- Places carry `provider`, `provider_place_id`, `source_attribution`,
  `verification_status` (`provider_live` | `cached` | `curated` | `unverified`).
- Curated catalog records are returned only when explicitly requested and are
  always labeled `curated` — never silently substituted for live data.
- Weather/routing results include `source` and `approximate` flags; failures
  return `available=false` / `route_available=false` with notes.
- Verification adapters record attempted/successful/unavailable providers;
  simulated adapters are off by default and flagged when enabled.
- Evidence scores are heuristic decision-support values, not calibrated
  probabilities; ML metrics come from synthetic scenarios and do not
  demonstrate real-world accuracy (stated in every research response).

---

## 6. Tests

```powershell
cd backend
pytest                 # 137 tests: unit, integration, API
python -m app.ml.evaluation   # 8 handcrafted policy checks
```

Tests run offline against SQLite with controlled provider fixtures; the
production path is PostgreSQL (verified by running `alembic upgrade head`
against a real server). No test touches real external services.

## 7. Configuration

Everything operational lives in environment variables — see `backend/.env.example`
for the full annotated list (database, JWT, hashing parameters, activation
policy, CORS, Redis, provider URLs + rate limits, discovery limits, planning
slot/cost tables, evidence thresholds + half-lives, verification limits,
Ollama settings, repair weights, ML/benchmark paths). Security-sensitive
values have no defaults and are validated at startup.
