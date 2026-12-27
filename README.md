# RailMind

> **One Railway Network. Multiple Intelligence Agents. One Living Digital Twin.**

RailMind is a full-stack **research and decision-support simulator** modeling a **Bhopal–Itarsi–Jabalpur (BPL–ET–JBP)** railway corridor (West Central Railway geography) with a deterministic physics/occupancy engine, Google OR-Tools CP-SAT recovery optimizer, safety-shielded Gymnasium RL environment, **10-agent LangGraph hierarchical orchestrator**, PostgreSQL/SQLite persistence, and a Next.js Command Center.

> **IMPORTANT DISCLAIMER — Synthetic Research Data & Non-Certified Simulator**
> - RailMind is **NOT** a certified railway signalling, interlocking, or live operational control system.
> - **No live Indian Railways API feed is used.** All timetables, train numbers, passenger O–D demand profiles, disruptions, platform counts, and interpolated intermediate station coordinates are **synthetically generated** (`data_origin = "synthetic_research_v1"`, `dataset_version = "bij-synth-v1.0"`, default `seed=42`).
> - Only publicly referenced corridor facts (e.g., WCR zone/divisions, 1,676 mm broad gauge 25 kV AC traction, major station coordinates/order for BPL, RKMP, ET, JBP) are cited as geographic context. See [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md).

---

## 1. Architecture Overview

```mermaid
flowchart TB
    UI["Next.js Command Center (TypeScript + Tailwind v4)"]
    API["FastAPI REST API (/api/v1)"]
    MEM["Versioned SimulationState (Monotonic state_version)"]
    DB["SQLAlchemy 2.x (PostgreSQL 16 / SQLite fallback)"]
    CORE["Deterministic Core: NetworkX, Physics, Occupancy, OR-Tools CP-SAT, Safety Validator, scikit-learn"]
    MAS["LangGraph 10-Agent Orchestrator (Agent 9 = Sole Mutator)"]
    RL["Isolated Gymnasium RailDispatchEnv (Safety-Shielded)"]

    UI <--> API
    API <--> MAS
    API <--> MEM
    API <--> DB
    MAS --> CORE
    MAS --> RL
    MAS -->|"state_version check (HTTP 409 on stale)"| MEM
    MEM <--> CORE
```

Key architectural invariants (see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)):
1. **Single Authoritative State:** Monotonically increasing `state_version` with optimistic concurrency (`StaleStateError` → `HTTP 409`).
2. **Exclusive Mutation Authority:** Only **Agent 9 (`SimulationExecutionAgent`)** applies validated plans to live simulation state.
3. **Deterministic Safety Boundary:** `SafetyVerificationAgent` (Agent 8) enforces block exclusion, infrastructure availability, platform compatibility/exclusion, route conflicts, state version matching, timetable integrity, and an RL safety shield.
4. **LLM-Independent Core:** Runs 100% deterministically offline with zero external LLM API dependency (`llm_mode = "offline_deterministic"`). Optional `LLM_PROVIDER` + `LLM_API_KEY` only enriches narrative explanations.

---

## 2. The 10 Specialist Agents (LangGraph `StateGraph`)

| # | Agent | Responsibility | State Authority |
|---|---|---|---|
| 1 | **Network Intel** | Corridor graph topology, bottlenecks, connectivity, alternative paths | Read-only |
| 2 | **Train Physics** | Hybrid kinematic speed, acceleration, braking distance & dwell estimates | Read-only |
| 3 | **Infrastructure Intel** | Blocks, signals (4-aspect abstract), track circuits, points, platforms | Read-only |
| 4 | **Timetable & Traffic** | Schedule adherence, headway conflicts, traffic ordering | Read-only |
| 5 | **Passenger Intel** | Boarding/alighting loads, transfer risk, passenger-weighted delay | Read-only |
| 6 | **Disruption Prediction** | Delay propagation & deterministic / scikit-learn risk estimates | Read-only |
| 7 | **Recovery Planning** | Generates candidate plans via OR-Tools CP-SAT or safety-shielded RL policy | Read-only (proposes) |
| 8 | **Safety Verification** | Validates candidate plans against hard invariants (rejects invalid plans) | Read-only (gates) |
| 9 | **Simulation Execution** | Verifies `state_version` and commits approved plans, emitting typed events | **SOLE MUTATOR** |
| 10 | **Performance & Research** | Post-action KPIs, counterfactual comparisons, persistent research memory | Read-only (analytics) |

---

## 3. Repository Layout

```text
railmind/
├── backend/                  # FastAPI, SQLAlchemy (27 tables), Alembic, engines, agents, RL
│   ├── app/
│   ├── alembic/
│   ├── requirements.txt      # Core dependencies (Python 3.12)
│   ├── requirements.lock.txt # Exact locked versions
│   ├── requirements-rl.txt   # Optional heavy PyTorch/SB3 dependencies
│   └── Dockerfile            # Multi-stage python:3.12-slim, non-root `railmind`
├── frontend/                 # Next.js 16 (App Router) + React 19 + TypeScript + Tailwind v4
│   ├── src/
│   ├── package.json
│   └── Dockerfile            # Multi-stage node:22-alpine, non-root `nextjs`
├── docs/                     # Architecture, DB, data sources, ADRs, risks, automation docs
├── .github/workflows/        # ci.yml, main.yml, healthcheck.yml, regression.yml, daily-maintenance.yml
├── .env.example              # Safe env var template (zero real secrets)
├── .gitignore
├── .dockerignore
├── docker-compose.yml        # Local PostgreSQL 16 + backend + frontend stack
├── render.yaml               # Render blueprint (backend Docker + managed Postgres, manual deploy)
└── vercel.json               # Vercel frontend config with security headers
```

---

## 4. Quickstart

### Option A — Local Development (Zero-Setup SQLite)

**1. Configure environment template**
```bash
cp .env.example .env
# Defaults work out-of-the-box with SQLite (sqlite:///./railmind.db) and offline deterministic mode.
```

**2. Backend (Python 3.12)**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Start API server (once backend/app/main.py is initialized)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- API health check: `http://localhost:8000/api/v1/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

**3. Frontend (Node.js 22+)**
```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```
- Command Center UI: `http://localhost:3000`

### Option B — Full-Stack Docker Compose (PostgreSQL 16)

```bash
# Optional: copy .env.example to .env and customize POSTGRES_PASSWORD for local dev
docker compose up --build
```
Services started:
- `postgres`: `postgres:16-alpine` bound to `127.0.0.1:5432` with `pg_isready` healthcheck and named volume `railmind_pgdata`.
- `backend`: FastAPI on `http://localhost:8000` (waits for healthy PostgreSQL; mounts `railmind_models` volume).
- `frontend`: Next.js on `http://localhost:3000` (waits for healthy backend; `NEXT_PUBLIC_API_URL` baked at build time).

---

## 5. Planned & Contracted API Overview (`/api/v1`)

> Exact route implementation status evolves during active development; see [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) for the full contract specification.

| Area | Endpoints |
|---|---|
| Health | `GET /api/v1/health` |
| Network & Entities | `GET /api/v1/network`, `GET /api/v1/stations`, `GET /api/v1/trains`, `GET /api/v1/infrastructure` |
| Disruptions | `GET /api/v1/disruptions`, `POST /api/v1/disruptions`, `GET /api/v1/disruptions/{id}` |
| Simulations | `POST /api/v1/simulations`, `GET /api/v1/simulations`, `GET /api/v1/simulations/{id}` |
| Simulation Controls | `POST /api/v1/simulations/{id}/start\|pause\|resume\|step\|reset` |
| Multi-Agent & Audit | `POST /api/v1/simulations/{id}/execute-agents`, `GET .../agents`, `GET .../events`, `GET .../audit` |
| Counterfactuals | `GET /api/v1/simulations/{id}/scenarios`, `POST /api/v1/simulations/{id}/compare` |
| Research & RL | `GET/POST /api/v1/research/experiments`, `GET /api/v1/research/metrics`, `GET /api/v1/research/models`, `POST /api/v1/research/models/train` |
| Analytics | `GET /api/v1/analytics/network`, `GET /api/v1/analytics/passengers`, `GET /api/v1/analytics/delays` |

---

## 6. Verification & Quality Checks

```bash
# Backend lint & tests (SQLite, deterministic seed=42)
cd backend
ruff check --exclude .venv .
APP_ENV=test DATABASE_URL=sqlite:///./test_local.db DEFAULT_SEED=42 pytest -v --tb=short

# Frontend lint, typecheck & production build
cd frontend
npm run lint
npx tsc --noEmit
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run build

# Infrastructure config validation
docker compose config --quiet
python3 -m json.tool vercel.json > /dev/null
```

---

## 7. CI/CD, Scheduled Automation & Deployment Guide

> **Deployment Status (Honest Disclosure):** Infrastructure manifests and GitHub Actions workflows are authored and YAML-validated locally. **No live GitHub remote, Render service, or Vercel deployment has been activated or verified yet.** See [`docs/AUTOMATION_STATUS.md`](docs/AUTOMATION_STATUS.md).

### GitHub Actions Workflows
- `.github/workflows/ci.yml` — PR validation (YAML/Compose/JSON validation, backend `ruff` + `pytest` + `pip-audit`, frontend `lint` + `tsc` + `build` + `npm audit`).
- `.github/workflows/main.yml` — `main` push validation (SQLite coverage, PostgreSQL 16 schema connectivity check, frontend build, Docker Buildx validation with `push: false`, manual deploy gate notice).
- `.github/workflows/healthcheck.yml` — Every 6 h UTC (`0 */6 * * *`); skips cleanly if `BACKEND_HEALTH_URL` / `FRONTEND_URL` are unset.
- `.github/workflows/regression.yml` — Nightly `20:00 UTC` (`01:30 IST`) synthetic deterministic regression + `seed=42` reproducibility check + artifact upload.
- `.github/workflows/daily-maintenance.yml` — Daily **06:00 IST (`Asia/Kolkata`) = `30 0 * * *` UTC** read-only audit with single-run concurrency lock (`railmind-daily-maintenance`), secret hygiene scan, verification checks, and Markdown report artifact. Never auto-merges or pushes to `main`.

### Cloud Deployment (Manual Approval Required)
1. **Backend + PostgreSQL (Render):** Connect the pushed GitHub repository in Render and apply [`render.yaml`](render.yaml) (`autoDeploy: false`). Set `CORS_ORIGINS` to your exact Vercel URL. Note that Render free web services sleep when idle (30–60 s cold start) and free PostgreSQL expires after 30 days.
2. **Frontend (Vercel):** Connect the repository in Vercel (uses [`vercel.json`](vercel.json) with security headers). Set `NEXT_PUBLIC_API_URL` to the HTTPS Render backend URL, then deploy.
3. **Post-Deploy Probes:** Add `BACKEND_HEALTH_URL` and `FRONTEND_URL` in GitHub Settings → Secrets and variables → Actions and run `healthcheck.yml`.

---

## 8. Documentation Index

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System design, invariants, monorepo layout
- [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) — Verified corridor facts vs. synthetic dataset assumptions
- [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md) — 27 normalized SQLAlchemy tables & ER diagram
- [`docs/TECHNOLOGY_DECISIONS.md`](docs/TECHNOLOGY_DECISIONS.md) — ADR summary & trade-offs
- [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) — Task board, API contract, test strategy
- [`docs/TECHNICAL_RISKS.md`](docs/TECHNICAL_RISKS.md) — Risk register & mitigations
- [`docs/AUTOMATION_ARCHITECTURE.md`](docs/AUTOMATION_ARCHITECTURE.md) — CI/CD topology & guardrails
- [`docs/SCHEDULED_WORKFLOW.md`](docs/SCHEDULED_WORKFLOW.md) — `06:00 IST` = `00:30 UTC` conversion & cron behavior
- [`docs/AUTOMATION_RUNBOOK.md`](docs/AUTOMATION_RUNBOOK.md) — Pause/resume, secrets, approval gates, Render free-tier caveats
- [`docs/AUTOMATION_STATUS.md`](docs/AUTOMATION_STATUS.md) — Honest local vs. live/unverified deployment status
