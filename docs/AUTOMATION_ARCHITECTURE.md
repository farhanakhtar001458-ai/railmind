# RailMind — Automation & CI/CD Architecture

> **Scope:** Documents the GitHub Actions pipelines, container build pipeline, cloud deployment blueprints, safety boundaries, and human-approval gates under `/home/antigravity/railmind/`.
> **Deployment Truth Note:** All automation files described here are **authored locally** and have **not yet been activated on a live GitHub remote, Render service, or Vercel project**. See [`AUTOMATION_STATUS.md`](AUTOMATION_STATUS.md).

## 1. Workflow & Deployment Topology

```mermaid
flowchart LR
    PR["Pull Request -> main"] --> CI["ci.yml (PR Validation)"]
    PUSH["Push -> main"] --> MAIN["main.yml (Full CI + PG16 + Docker)"]
    MAIN --> GATE["Human Approval Gate (No Auto-Deploy)"]
    GATE -.->|"Manual Blueprint Approval"| RENDER["Render (render.yaml: API + PG16)"]
    GATE -.->|"Manual Project Link"| VERCEL["Vercel (vercel.json: Next.js)"]

    CRON1["Every 6h UTC"] --> HC["healthcheck.yml (Graceful Skip if Unset)"]
    HC -.-> RENDER
    HC -.-> VERCEL

    CRON2["20:00 UTC Nightly"] --> REG["regression.yml (seed=42 Reproducibility)"]
    REG --> ART1["Artifact: regression reports (30d)"]

    CRON3["00:30 UTC / 06:00 IST Daily"] --> DAILY["daily-maintenance.yml (Read-Only Lock)"]
    DAILY --> ART2["Artifact: daily-maintenance-report.md (30d)"]
```

## 2. Workflow Inventory

| Workflow File | Triggers | Permissions | Concurrency Lock | Timeout | Mutates Repo / Deploys? |
|---|---|---|---|---|---|
| `.github/workflows/ci.yml` | `pull_request` (`main`), `workflow_dispatch` | `contents: read` | `ci-${{ github.workflow }}-${{ github.ref }}` (`cancel-in-progress: true`) | 5–15 min/job | No |
| `.github/workflows/main.yml` | `push` (`main`), `workflow_dispatch` | `contents: read` | `main-${{ github.ref }}` (`cancel-in-progress: false`) | 15–25 min/job | No (validates Docker builds only; `push: false`) |
| `.github/workflows/healthcheck.yml` | `0 */6 * * *` (UTC), `workflow_dispatch` | `contents: read` | `railmind-healthcheck` (`cancel-in-progress: false`) | 10 min | No (skips cleanly if URLs unset) |
| `.github/workflows/regression.yml` | `0 20 * * *` (UTC), `workflow_dispatch` | `contents: read` | `railmind-regression` (`cancel-in-progress: false`) | 20 min | No (uploads 30-day artifacts) |
| `.github/workflows/daily-maintenance.yml` | `30 0 * * *` (UTC = **06:00 IST**), `workflow_dispatch` | `contents: read`, `pull-requests: read`, `issues: read`, `actions: read` | `railmind-daily-maintenance` (`cancel-in-progress: false`) | 20 min | No (read-only audit + report artifact) |

## 3. Security & Guardrail Architecture

1. **Least-Privilege Tokens:** Every workflow defaults to `contents: read`. No workflow grants `contents: write`, `pull-requests: write`, or `packages: write`.
2. **Secret Hygiene:**
   - Zero secrets are committed to `.env.example`, Dockerfiles, `docker-compose.yml`, `render.yaml`, `vercel.json`, or workflows.
   - Dynamic secrets/variables in workflows (`BACKEND_HEALTH_URL`, `FRONTEND_URL`, `GH_TOKEN`) are bound via `env:` blocks instead of direct shell interpolation.
   - `daily-maintenance.yml` runs a tracked-file `.env*` and secret-pattern check reporting **filenames and match counts only** (never matched values).
3. **Pinned Actions:** Workflows use major-pinned official actions (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`, `actions/upload-artifact@v4`, `docker/setup-buildx-action@v3`, `docker/build-push-action@v6`). Full 40-char commit-SHA pinning is recommended for hardened production forks (see [`AUTOMATION_RUNBOOK.md`](AUTOMATION_RUNBOOK.md)).
4. **Non-Root Container Builds:**
   - `backend/Dockerfile`: multi-stage `python:3.12-slim`, isolated `/opt/venv`, user `railmind` (`UID 10001`), explicit `COPY` list (no `.venv`/`.env`/`*.db` leakage), `HEALTHCHECK` against `http://127.0.0.1:8000/api/v1/health`.
   - `frontend/Dockerfile`: multi-stage `node:22-alpine`, `npm ci`, `npm run build` with build-arg `NEXT_PUBLIC_API_URL`, prod-only `node_modules` via `npm ci --omit=dev`, user `nextjs` (`UID 1001`), `HEALTHCHECK` on port `3000`.
5. **Single-Run Concurrency Locking:** Scheduled workflows (`healthcheck.yml`, `regression.yml`, `daily-maintenance.yml`) use fixed concurrency groups with `cancel-in-progress: false` so slow runs never collide or interrupt an active report/audit.
6. **Mandatory Human-Approval Gates:**
   - `render.yaml` explicitly sets `autoDeploy: false`.
   - `main.yml` ends with an explicit notice confirming no cloud deploy was executed.
   - Any code fixes, dependency upgrades, or secret rotations require a human-reviewed PR into `main`.

## 4. Facts vs. Assumptions

- **Verified Facts (from repository inspection):**
  - Backend targets Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2.x with `psycopg[binary]` v3, Alembic, OR-Tools, LangGraph, Gymnasium, scikit-learn, pytest, and ruff (`backend/requirements.txt`, `backend/app/config.py`, `backend/app/database/session.py`).
  - Frontend targets Node 22 / Next.js `16.5.3` with React `19.3.1`, TypeScript 5, ESLint 10, Tailwind v4 via `@tailwindcss/turbopack`, `@xyflow/react`, `recharts`, and `lucide-react` (`frontend/package.json`, `frontend/next.config.ts`).
  - Backend default database fallback is `sqlite:///./railmind.db`; production PostgreSQL uses `postgresql+psycopg://...`.
- **Assumptions:**
  - `backend/app/main.py` exposes `app` on port `8000` with `GET /api/v1/health` returning HTTP `200` and JSON containing a `"status"` key (planned per `docs/IMPLEMENTATION_PLAN.md`).
  - `frontend/Dockerfile` assumes `next start` runs cleanly with `npm ci --omit=dev` dependencies in Next.js `16.5.3` (verify once full UI + Docker daemon build is run).
  - External GitHub repository remote, secrets, Render account, and Vercel account are not yet connected.
