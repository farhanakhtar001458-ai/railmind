# RailMind — System Architecture

> **Tagline:** One Railway Network. Multiple Intelligence Agents. One Living Digital Twin.
> **Disclaimer:** Research & decision-support simulator only — NOT a certified railway signalling or live operational control system.

```mermaid
flowchart TB
    UI["Next.js Command Center (TypeScript + Tailwind v4)"]
    API["FastAPI REST API (/api/v1)"]
    BUS["In-Process Typed Event Bus (Redis-ready interface)"]
    MEM["Versioned Simulation State Store (Shared Memory)"]
    DB["SQLAlchemy ORM (PostgreSQL / SQLite fallback)"]

    subgraph Core["Deterministic Computational Core"]
        TWIN["Digital Twin Graph (NetworkX)"]
        PHYS["Hybrid Physics & Timetable Engine"]
        INFRA["Infrastructure, Blocks, Signals, Platforms, Points"]
        DISR["Disruption Injection & Delay Propagation"]
        OPT["OR-Tools CP-SAT Recovery Optimizer"]
        VAL["Independent Safety Invariant Validator"]
        PRED["Deterministic + scikit-learn Delay Predictors"]
        PAX["Synthetic Passenger Demand & Connections"]
    end

    subgraph MAS["Hierarchical Multi-Agent System (LangGraph StateGraph)"]
        ORCH["Master Orchestrator (Bounded retries, typed state)"]
        A1["1. Network Intel"]
        A2["2. Train Physics"]
        A3["3. Infrastructure Intel"]
        A4["4. Timetable & Traffic"]
        A5["5. Passenger Intel"]
        A6["6. Disruption Prediction"]
        A7["7. Recovery Planning"]
        A8["8. Safety Verification"]
        A9["9. Simulation Execution (SOLE MUTATOR)"]
        A10["10. Performance & Research"]
    end

    subgraph Learning["Isolated Research & Adaptive Learning"]
        ENV["Gymnasium RailDispatchEnv (Safety-Shielded)"]
        POL["Trained Linear/Q Policy + Deterministic Fallback"]
        RMEM["Persistent Research Memory (Similarity & Weights)"]
    end

    UI <--> API
    API <--> ORCH
    API <--> DB
    API <--> MEM
    ORCH --> A1 & A2 & A3 & A4 & A5 & A6
    A1 & A2 & A3 & A4 & A5 & A6 --> A7
    A7 --> OPT
    A7 --> POL
    POL --> ENV
    A7 --> A8
    A8 --> VAL
    A8 -->|VALID| A9
    A8 -->|REJECTED| A7
    A9 -->|state_version check| MEM
    A9 --> BUS
    A9 --> A10
    A10 --> RMEM
    RMEM --> DB
    BUS --> DB
    MEM <--> Core
```

## Architectural Invariants

1. **Single Authoritative State:** `SimulationState` in `backend/app/core/state.py` holds the live authoritative world snapshot with monotonically increasing `state_version: int`.
2. **Optimistic Concurrency / Stale Action Guard:** Every `RecoveryAction` and mutation command must reference `base_state_version == state.state_version`; mismatches are rejected with `StaleStateError` (`HTTP 409`).
3. **Exclusive Mutation Authority:** Agents 1–8 and Agent 10 are strictly read-only with respect to live infrastructure state. **Only Agent 9 (`SimulationExecutionAgent`)** applies validated plans to the digital twin.
4. **Deterministic Safety Boundary:** `SafetyVerificationAgent` delegates to `backend/app/engine/constraints.py`, checking:
   - No incompatible simultaneous block occupancy (`BLOCK_EXCLUSION`)
   - No entry into unavailable/failed track, block, or track-circuit (`INFRA_AVAILABLE`)
   - No incompatible platform length/type or overlapping platform reservation (`PLATFORM_COMPATIBILITY`, `PLATFORM_EXCLUSION`)
   - No point/junction conflicting route reservations (`ROUTE_CONFLICT`)
   - Valid `state_version` match (`STATE_VERSION_MATCH`)
   - No negative delays or invalid timetable sequences (`TIMETABLE_INTEGRITY`)
   - No RL action bypassing hard constraints (`RL_SAFETY_SHIELD`)
5. **LLM-Independent Core:** LangGraph orchestrates all 10 specialist agents deterministically. An optional LLM narrative adapter can enrich explanations if `LLM_API_KEY` is set, with zero operational dependency on external APIs.
6. **Experiment Isolation:** Training runs and counterfactual evaluations clone snapshots via `state.clone_snapshot()` and persist separately inside `research_experiments`, `learning_models`, and `model_evaluations` without mutating active simulation runs.

## Monorepo Layout

```
railmind/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI entrypoint, CORS, headers, request IDs, lifespan
│   │   ├── config.py              # Pydantic Settings from env vars
│   │   ├── core/                  # state.py, events.py, versioning.py, security.py, logging.py
│   │   ├── data/                  # corridor_bij.py (21 stations), generator.py, validator.py
│   │   ├── engine/                # graph.py, infrastructure.py, physics.py, timetable.py,
│   │   │                          # passenger.py, occupancy.py, propagation.py, constraints.py,
│   │   │                          # optimizer.py, prediction.py, simulator.py
│   │   ├── agents/                # contracts.py, orchestrator.py + 10 specialist agents
│   │   ├── learning/              # environment.py, policies.py, training.py, evaluation.py, memory.py
│   │   ├── database/              # session.py, models.py (27 normalized tables)
│   │   ├── repositories/          # data access helpers
│   │   ├── schemas/               # Pydantic API request/response schemas
│   │   ├── services/              # simulation_service.py, counterfactual_service.py, research_service.py
│   │   └── api/                   # /api/v1 routers (health, network, stations, trains, ...)
│   ├── alembic/                   # Database migrations
│   ├── tests/                     # unit, integration, API, agent, invariant, reproducibility tests
│   ├── scripts/                   # seed_db.py, run_demo.py, train_rl.py
│   ├── requirements.txt
│   ├── requirements.lock.txt
│   └── Dockerfile
├── frontend/                      # Next.js App Router + TypeScript + Tailwind v4
│   └── src/
│       ├── app/                   # Command Center + 9 specialized views
│       ├── components/            # CorridorMap, AgentFlowGraph, Charts, Tables, Controls
│       ├── lib/                   # api.ts, types.ts
│       └── styles/                # design tokens
├── docs/                          # Research, ADRs, API, DB, Test, Automation, Daily Reports
├── .github/workflows/             # ci.yml, main.yml, healthcheck.yml, regression.yml, daily-maintenance.yml
├── docker-compose.yml             # Backend + Frontend + PostgreSQL
├── render.yaml                    # Render Blueprint (Backend + Postgres)
└── vercel.json                    # Vercel config (Frontend)
```
