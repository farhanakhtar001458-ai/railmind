# RailMind — Automation & Deployment Status

> **Strict Honesty Policy:** This file records **only** verified local checks vs. unverified remote/cloud states. It never claims a live cloud deployment or scheduled GitHub Actions run succeeded without direct execution proof.

**Last Updated:** 2026-12-27

---

## 1. Local Artifacts Status

| Component | Path | Status | Verification Notes |
|---|---|---|---|
| Root `.gitignore` | `.gitignore` | Created locally | Covers Python/venv/SQLite `.db`, Node/`node_modules`/`.next`, `.env*` (preserves `.env.example`), artifacts/models, Playwright/CI reports |
| Root `.dockerignore` | `.dockerignore` | Created locally | Excludes `.git`, `.env*`, `.venv`, `node_modules`, `.next`, `*.db*`, reports, docs |
| Env template | `.env.example` | Created locally | Clearly separates `NEXT_PUBLIC_API_URL` and backend vars (`DATABASE_URL`, `CORS_ORIGINS`, `APP_ENV`, `DEFAULT_SEED`, `LLM_PROVIDER`, `LLM_API_KEY`, `RATE_LIMIT_PER_MIN`, `SOLVER_TIME_LIMIT_SEC`) — zero real secrets |
| Backend Dockerfile | `backend/Dockerfile` | Created locally | Multi-stage `python:3.12-slim`, isolated `/opt/venv`, non-root `railmind` (`UID 10001`), `HEALTHCHECK` against `/api/v1/health`, `uvicorn` on `8000` |
| Frontend Dockerfile | `frontend/Dockerfile` | Created locally | Multi-stage `node:22-alpine`, `npm ci`, `npm run build`, prod-only deps, non-root `nextjs` (`UID 1001`), `npm start` on `3000` |
| Docker Compose | `docker-compose.yml` | Created locally | `postgres:16-alpine` (healthcheck + named volume), `backend` (healthy Postgres dep), `frontend` (healthy backend dep) — syntax validated via `yaml.safe_load` & `docker compose config` (see validation log below) |
| Render Blueprint | `render.yaml` | Created locally | Managed PG 16 (`free`) + Docker FastAPI web service (`free`, `autoDeploy: false`, `healthCheckPath: /api/v1/health`, scheme rewrite for `psycopg` v3) |
| Vercel Config | `vercel.json` | Created locally | Builds `frontend` Next.js app with hardened baseline security headers |
| PR CI Workflow | `.github/workflows/ci.yml` | Created locally | YAML validated locally |
| Main CI Workflow | `.github/workflows/main.yml` | Created locally | YAML validated locally |
| Health Check Workflow | `.github/workflows/healthcheck.yml` | Created locally | YAML validated locally (`0 */6 * * *`, skips gracefully when URLs unset) |
| Nightly Regression | `.github/workflows/regression.yml` | Created locally | YAML validated locally (`0 20 * * *`, `seed=42` reproducibility + artifact upload) |
| Daily Maintenance | `.github/workflows/daily-maintenance.yml` | Created locally | YAML validated locally (`30 0 * * *` UTC = `06:00 IST`, single-run lock, read-only permissions, report artifact) |

---

## 2. Live / Remote Activation States (**UNVERIFIED / NOT YET ACTIVE**)

| Item | State | What Is Required to Activate |
|---|---|---|
| GitHub remote repository & push | **Not active / local only** | `git remote -v` is currently empty; no commits pushed yet |
| GitHub Actions CI & cron triggers | **Not active** | Push workflows to default branch (`main`) on GitHub; verify first `workflow_dispatch` runs |
| GitHub branch protection rules | **Not configured** | Enable in GitHub Settings → Branches (`main`) requiring PR review & `ci.yml` checks |
| GitHub Actions vars/secrets (`BACKEND_HEALTH_URL`, `FRONTEND_URL`) | **Not configured** | Set in GitHub Settings → Secrets and variables → Actions after live cloud deploy (`healthcheck.yml` skips cleanly until set) |
| Render backend (`railmind-api`) & Postgres (`railmind-db`) | **Not deployed / Unverified** | Connect repo in Render Dashboard, review `render.yaml`, set `CORS_ORIGINS`, approve manual deploy, verify `GET /api/v1/health` |
| Vercel frontend (`railmind`) | **Not deployed / Unverified** | Connect repo in Vercel Dashboard, set `NEXT_PUBLIC_API_URL`, deploy, verify UI connects to Render API without CORS errors |
| Full container image runtime (`docker compose up`) | **Not yet run against completed app** | Backend `app/main.py` and full frontend UI screens are in concurrent development; run end-to-end Docker build & smoke test once both are finalized |
| Live Indian Railways feeds | **Not used (by design)** | RailMind uses synthetic research data (`bij-synth-v1.0`, `seed=42`); no external railway API is connected |

---

## 3. Next Steps Before Going Live

1. Complete backend (`app/main.py`, engines, agents, Alembic migration, `pytest` suite) and frontend screens.
2. Run local Docker build and smoke test (`docker compose up --build` → check `/api/v1/health` and UI).
3. Initialize remote GitHub repo, push `main`, configure branch protection.
4. Manually trigger `ci.yml`, `main.yml`, `regression.yml`, and `daily-maintenance.yml` via **Actions → Run workflow** to confirm green execution on GitHub runners.
5. Deploy backend on Render (`render.yaml`) and frontend on Vercel (`vercel.json`); configure `CORS_ORIGINS` and `NEXT_PUBLIC_API_URL`.
6. Set `BACKEND_HEALTH_URL` and `FRONTEND_URL` in GitHub repo variables/secrets, trigger `healthcheck.yml`, and update this status file with verified URLs and dates.
