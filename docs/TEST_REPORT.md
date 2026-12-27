# RailMind Test, Static Analysis & Security Audit Report

**Audit Date:** 2026-12-27 (UTC)  
**Target:** `/home/antigravity/railmind/`  
**Live Endpoints Audited:** Backend `http://127.0.0.1:8000` (`/api/v1/health`) · Frontend `http://127.0.0.1:3000`  
**Auditor Role:** Independent QA, Reliability & Security Auditor  

> [!IMPORTANT]
> No application source files were modified during this audit. All findings are reported verbatim with exact file paths, line numbers, and reproduction evidence.

## 1. Execution Summary

| Gate | Command | Result | Details |
| :--- | :--- | :--- | :--- |
| Backend unit + integration tests | `.venv/bin/pytest --cov=app --cov-report=term-missing` (in `backend/`) | **PASS** | `21 passed` in `29.84s` (0 failed, 0 skipped) |
| Backend coverage | Same pytest-cov run | **80%** | `5817` statements, `1184` missed (see [COVERAGE_REPORT.md](COVERAGE_REPORT.md)) |
| Backend lint | `.venv/bin/ruff check app tests scripts` (in `backend/`) | **PASS** | `All checks passed!` (exit `0`) |
| Frontend typecheck | `npx tsc --noEmit` (in `frontend/`) | **PASS** | Exit `0`, zero TypeScript errors |
| Frontend lint | `npm run lint` (in `frontend/`) | **PASS** | Exit `0`, zero ESLint errors/warnings |
| Frontend prod build | `npm run build` | **NOT RUN** | Intentionally skipped to avoid overwriting the live running `.next/` server directory |
| Frontend dependency audit | `npm audit --omit=dev --json` (in `frontend/`) | **PASS** | `0` vulnerabilities (`critical: 0, high: 0, moderate: 0, low: 0, info: 0`) |
| Backend dependency audit | `pip-audit` | **NOT RUN** | `backend/.venv/bin/python` has no `pip` module / `pip-audit` not installed |
| Playwright E2E + responsive | `python3 scripts/e2e_playwright.py` | **FAIL** | Critical crash on `/audit` after an agent run is persisted (see [E2E_REPORT.md](E2E_REPORT.md), [BUG_REPORT.md](BUG_REPORT.md)) |

## 2. Backend Pytest Breakdown

```text
platform linux -- Python 3.12.16, pytest-9.2.0, pluggy-1.7.0
collected 21 items

tests/test_agents_opt_rl.py .........                                    [ 42%]
tests/test_api_integration.py ....                                       [ 61%]
tests/test_simulation_core.py ........                                   [100%]

21 passed in 29.84s
TOTAL: 5817 stmts, 1184 miss, 80% coverage
```

## 3. API Contract & Live Behavior Checks

| Check | Endpoint | Observed Status & Payload Summary | Result |
| :--- | :--- | :--- | :--- |
| Health (GET) | `GET /api/v1/health` | `200 OK` (`0.005s`), `status: "ok"`, `database_ok: true`, `database_dialect: "sqlite"`, `dataset_version: "bij-synth-v1.0"`, `llm_mode: "offline_deterministic"` | PASS |
| Health (HEAD) | `HEAD /api/v1/health` | `405 Method Not Allowed` (`allow: GET`) — default FastAPI behavior (`curl -sI` fails) | NOTE (BUG-009) |
| Missing simulation | `GET /api/v1/simulations/nonexistent-id-check` | `404 Not Found`, structured envelope `error.code = "HTTP_404"`, `error.request_id = "req-d2e82d79515f"`, message double-quoted (`"\"Simulation 'nonexistent-id-check' not found.\""`) | PASS (minor polish BUG-008) |
| Validation error | `POST /api/v1/simulations/sim-bij-default/step` (`{"steps": 9999}`) | `422 Unprocessable Entity`, structured envelope `error.code = "VALIDATION_ERROR"`, `details.errors[0].type = "less_than_equal"` (no stack trace) | PASS |
| Research metrics | `GET /api/v1/research/metrics` | `200 OK` (**`2.031s`**) — re-trains `MLDelayPredictor` (Ridge + GBR) on every GET | WARN (BUG-004) |
| Simulations list | `GET /api/v1/simulations` | `200 OK`, `station_count: 21`, `section_count: 47`, `block_count: 128`, `train_count: 16`, `total_platforms: 62` | PASS |
| Audit trail payload | `GET /api/v1/simulations/sim-bij-default/audit` | `200 OK`, returns `agent_runs[].agent_run_id` (mismatch with frontend expecting `id`) | **FAIL (BUG-001)** |

## 4. Security & Safety Boundary Audit

### 4.1 Codebase Static Scans
- **Hardcoded secrets / API keys / tokens:** Scanned `backend/app`, `backend/scripts`, `frontend/src`, `docker-compose.yml`, `render.yaml`, `vercel.json`, `.env.example`. **Zero real secrets found.** Only optional env-driven `llm_api_key: str | None = None` (`backend/app/config.py:46`) and local-dev placeholder `change_me_local_dev_only` in `.env.example` / `docker-compose.yml`. Git repository has no commits yet (`On branch main / No commits yet`); no `.env` or `.db` files staged.
- **Unsafe sinks / deserialization / injection:** Scanned `backend/app`, `backend/scripts`, `frontend/src` for `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `document.write`, `eval(`, `exec(`, `pickle.load`/`pickle.dump`, `yaml.load(`, `marshal`, `shelve`, `subprocess`, `os.system`, `os.popen`, `shell=True`, `tempfile.mktemp`, `md5(`, `sha1(`, and raw SQL string interpolation (`f"SELECT `, `f"INSERT `, `f"UPDATE `, `f"DELETE `). **Zero unsafe occurrences found.** (The sole `.exec(` hit is a regex call `/^a(\d+)$/.exec(node.id)` at `frontend/src/components/AgentWorkflowGraph.tsx:432`.)
- **SQL parameterization:** All DB access uses SQLAlchemy 2.x ORM / `select(...)` or constant `text("SELECT 1")` (`backend/app/api/health.py:21`) and static SQLite PRAGMAs (`backend/app/database/session.py:30-31`).
- **Model artifact persistence:** Pure JSON (`json.dumps` / `json.loads`) in `backend/app/learning/policies.py:172,178` and `memory.py:188,196` (no `pickle`).

### 4.2 CORS & HTTP Security Headers (Live)
- **Backend CORS allowlist:** `backend/app/config.py:33` defaults to `http://localhost:3000,http://127.0.0.1:3000` (no wildcard `*`).
  - Live preflight `OPTIONS /api/v1/disruptions/inject` with `Origin: https://evil.example.com`: **`400 Bad Request`**, no `access-control-allow-origin` header returned.
  - Live preflight with `Origin: http://127.0.0.1:3000`: **`200 OK`**, `access-control-allow-origin: http://127.0.0.1:3000`, `access-control-allow-credentials: true`.
  - Minor hardening notes: `config.py:55-59` does not reject `*` if misconfigured via env, and `main.py:72` uses `allow_headers=["*"]`.
- **Backend security headers (`GET /api/v1/health`):**
  - `x-request-id: req-4fe6ff0e9af1`
  - `x-content-type-options: nosniff`
  - `x-frame-options: DENY`
  - `referrer-policy: strict-origin-when-cross-origin`
  - `permissions-policy: geolocation=(), microphone=(), camera=()`
  - Gap: `429` rate-limit early return in `backend/app/core/security.py:35-44` omits these headers (BUG-006).
- **Frontend security headers (`GET http://127.0.0.1:3000/`):**
  - Exposes `X-Powered-By: Next.js`.
  - Missing `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy` when served directly via `next start` / Docker (headers are only configured in `vercel.json:7-41`, not `frontend/next.config.ts`). See BUG-005.

### 4.3 Rate Limiting & Authentication
- Sliding-window limiter in `backend/app/core/security.py:14-45` enforces `rate_limit_per_min` (default `120`) on `POST`, `PUT`, `PATCH`, `DELETE` under `/api/`.
- Gaps: Does not rate-limit expensive `GET /api/v1/research/metrics` (`2.031s`), and `_hits` dictionary never evicts stale IP keys (BUG-006).
- Authentication/RBAC: **None** on `/api/v1/*` mutating routes. Acceptable for an isolated local synthetic research simulator; required before any shared/public deployment.

### 4.4 Deterministic Safety Boundary Verification
- **Agent 9 sole mutator:** Verified via static scan across `backend/app/agents/*.py` — only `execution_agent.py` mutates `SimulationState` fields (`pending_hold_sec`, `status`, `scheduled_start_sec`, `reserved_by_train_id`, `occupied_by_train_id`, `route_section_ids`, `rerouted`, `target_speed_ms`, `active_policy_version`, `bump_version()`). `timetable_agent.py:43` and `infrastructure_agent.py:33` perform read-only comparisons (`==`).
- **Pre-execution verification gate:**
  - `orchestrator.py:214-225`: `_route_after_verification` routes to `execution` **only** when `validation_result.passed` is true and `auto_execute` is true; otherwise retries (bounded by `max_retries` and `timeout_sec`) or fails closed to `research`.
  - `verification_agent.py:33-50`: wraps deterministic `validate_plan(state, plan)` and explicitly rejects `INFEASIBLE` and `UNKNOWN` solver statuses.
  - `execution_agent.py:39-95`: independently enforces Gate 1 (`assert_state_version(plan.base_state_version, state.state_version, ...)` raising/catching `StaleStateError`), Gate 2 (`validation_result.passed` and matching `plan_id`), Gate 3 (rejects `INFEASIBLE`/`UNKNOWN`), and final pre-commit `validate_plan(state, plan)` recheck before any state mutation.
- **Counterfactual isolation:** `railmind_service.py:420,430-459` clones `SimulationState` via `clone_snapshot()` for every strategy before calling `validate_plan` and `exec_agent.run(cloned, ...)` — live authoritative state is never mutated during comparisons.
