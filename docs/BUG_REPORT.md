# RailMind Bug, Security & Reliability Findings Report

**Audit Date:** 2026-12-27 (UTC)  
**Scope:** Full-stack live runtime (`127.0.0.1:8000` & `127.0.0.1:3000`) + static code & config audit  
**Policy:** Bugs are documented without silently patching app code or weakening test assertions.

## Severity Summary

| Severity | Count | IDs |
| :--- | :---: | :--- |
| **Critical** | 1 | BUG-001 |
| **High** | 1 | BUG-002 |
| **Medium** | 4 | BUG-003, BUG-004, BUG-005, BUG-006 |
| **Low / Polish / Note** | 4 | BUG-007, BUG-008, BUG-009, BUG-010 |

---

## BUG-001 — CRITICAL: `/audit` Page Crashes Completely Once Any Agent Run Exists

- **Files & Lines:**
  - `frontend/src/app/audit/page.tsx:318-320`
  - `frontend/src/types/railmind.ts:494-495`
  - `backend/app/repositories/rail_repo.py:554-556`
- **Root Cause:** Backend `list_recent_agent_runs()` returns `"agent_run_id": r.id`, whereas the frontend TypeScript type `AgentRunRecord` declares `id: string` and `audit/page.tsx` executes:
  ```tsx
  <tr key={r.id}>
    <th scope="row" className="text-[#e6edf3]">
      {r.id.slice(0, 12)}
    </th>
  ```
  When `runs` is non-empty, `r.id` is `undefined`, throwing `TypeError: Cannot read properties of undefined (reading 'slice')` and crashing the entire `/audit` route.
- **Repro:**
  1. Execute a 10-agent workflow on `/agents` (e.g., produces `arun-4eb7c40efe` in SQLite).
  2. Navigate to or reload `http://127.0.0.1:3000/audit`.
  3. **Actual:** White Next.js error boundary `"This page couldn't load"` (`desktop_audit.png`, `pageerror: Cannot read properties of undefined (reading 'slice')` ×2).
  4. **Expected:** Agent Execution Runs table renders persisted run IDs, validation matrix, and recovery plans.
- **Recommended Fix:** Standardize field name between backend and frontend (either update `AgentRunRecord` to `agent_run_id: string` and render `(r.agent_run_id ?? "").slice(0, 12)` in `audit/page.tsx`, or return both `id` and `agent_run_id` in `rail_repo.py` and keep types aligned). Add a Playwright regression test that visits `/audit` after running agents.

---

## BUG-002 — HIGH: `NEXT_PUBLIC_API_URL` Missing `/api/v1` in Deployment Defaults

- **Files & Lines:**
  - `frontend/src/lib/api.ts:31-33`
  - `.env.example:11`
  - `docker-compose.yml:69,75`
  - `frontend/Dockerfile:5,35`
- **Root Cause:** `api.ts` defaults to `"http://localhost:8000/api/v1"` and concatenates endpoint paths directly (e.g., `${API_BASE_URL}/health`). However, `.env.example`, `docker-compose.yml`, and `frontend/Dockerfile` all default `NEXT_PUBLIC_API_URL` to `"http://localhost:8000"` without `/api/v1`.
- **Impact:** Any Docker Compose, Dockerfile, or `.env.example`-based deployment will call `http://localhost:8000/health` and `http://localhost:8000/simulations` (HTTP `404`), leaving the UI permanently offline. (The current local dev server only worked because `NEXT_PUBLIC_API_URL` was unset and fell back to the hardcoded default.)
- **Recommended Fix:** Update `.env.example`, `docker-compose.yml`, and `frontend/Dockerfile` to `http://localhost:8000/api/v1` **and/or** normalize `API_BASE_URL` in `frontend/src/lib/api.ts` to append `/api/v1` when absent.

---

## BUG-003 — MEDIUM: Overlapping `REJECT LOOP` Edge Label on `/agents` React Flow DAG

- **File & Lines:** `frontend/src/components/AgentWorkflowGraph.tsx:351-373`
- **Observed Defect:** In `reports/screenshots/desktop_agents.png`, the dashed `a8-a7-reject` edge (`label: "REJECT LOOP"`, `type: "smoothstep"`) connects `a8` back to `a7` using the default horizontal handles; its label overlaps the right border of node `A7` and appears visually clipped (`EJECT LOOP`).
- **Recommended Fix:** Use dedicated bottom `sourceHandle` / `targetHandle` ports (or a custom SVG path/offset label positioned clearly below `A7`–`A8`) so `PASS` and `REJECT LOOP` never collide with node borders.

---

## BUG-004 — MEDIUM: `GET /api/v1/research/metrics` Re-Trains ML Models on Every Request (CPU DoS / Latency)

- **File & Lines:** `backend/app/api/research.py:45-52`
- **Observed Evidence:**
  ```text
  health: 200 0.005016s
  research/metrics: 200 2.031364s
  ```
  Every unauthenticated, un-rate-limited `GET /api/v1/research/metrics` instantiates `MLDelayPredictor(seed=sim.state.seed)` and runs `predictor.train()` (Ridge + Gradient Boosting) synchronously.
- **Impact:** Slow `/research` page loads (`2.87s` total in Playwright) and trivial CPU exhaustion vector if exposed to concurrent clients.
- **Recommended Fix:** Cache benchmark output keyed by `(dataset_version, seed)` (or compute once at startup / background task) and expose an explicit cached read vs rate-limited recompute option.

---

## BUG-005 — MEDIUM: Frontend Security Headers Missing Outside Vercel (`next.config.ts`)

- **Files & Lines:** `frontend/next.config.ts:1-18`, `vercel.json:7-41`
- **Observed Live Evidence (`curl -s -D - -o /dev/null http://127.0.0.1:3000/`):**
  - Exposes `X-Powered-By: Next.js`.
  - Returns **none** of `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, or `Content-Security-Policy`.
- **Impact:** Self-hosted / Docker Compose deployments lack clickjacking, MIME-sniffing, and header-hardening protections that were only declared in `vercel.json`.
- **Recommended Fix:** Add `poweredByHeader: false` and an async `headers()` block in `frontend/next.config.ts` mirroring `vercel.json`.

---

## BUG-006 — MEDIUM: Backend Rate Limiter & CORS Hardening Gaps

- **Files & Lines:**
  - `backend/app/core/security.py:20,27-45`
  - `backend/app/config.py:55-59`
  - `backend/app/main.py:67-73`
  - `backend/app/services/railmind_service.py:46`
- **Findings:**
  1. `security.py:35-44`: Returning `JSONResponse(status_code=429, ...)` bypasses lines `48-52`, omitting `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy` on 429 responses.
  2. `security.py:20,30`: `self._hits` defaultdict never prunes inactive IP keys (unbounded memory growth under varied source IPs).
  3. `security.py:27`: Rate limit covers mutating verbs only, leaving expensive `GET /api/v1/research/metrics` (`2.03s`) unlimited.
  4. `config.py:55-59`: `cors_origin_list` does not strip/reject `"*"` if misconfigured alongside `allow_credentials=True`. `main.py:72` uses `allow_headers=["*"]`.
  5. `railmind_service.py:46`: `POST /api/v1/simulations` places simulators in `self._simulators` with no upper cap (memory exhaustion risk under repeated creation).
  6. **Auth boundary note:** Zero authentication/RBAC exists on mutating `/api/v1/*` routes (acceptable for local synthetic simulator only; mandatory before public deployment).

---

## BUG-007 — LOW: Recovery Comparison Estimate vs Rollout Cost Divergence & Agent Strategy UX

- **Observed Evidence (`reports/screenshots/desktop_recovery.png`, `e2e_results.json`):**
  - At `sim-bij-default` `v9` (`t=50s`), `baseline` and `conservative` both achieved `0.00m` delay and `0.00` objective cost, whereas `optimized` and `rl` proactively rerouted a train onto a relief line, yielding `0.00m` rollout delay and `2.00` objective cost (reroute penalty), while the trade-off text stated `"Est delay 16.1 min (baseline 0.0 min)"`.
  - Additionally, on `/agents`, selecting `strategy: optimized (CP-SAT)` returned `selected_strategy: conservative` because `recovery_agent.py:125-130` chooses `min(feasible_non_base, key=objective_cost)` unless preference is explicitly `"conservative"` or `"rl"`. (Design choice, not a safety flaw — UI copy should clarify `"auto (lowest cost)"` vs forcing `"optimized"`.)
- **Recommended Fix:** Clarify in the `/recovery` UI that CP-SAT's pre-rollout estimate differs from the fixed `horizon_steps` (300s) rollout when trains have not yet reached the disrupted Midghat section, and clarify agent strategy selection semantics in `/agents`.

---

## BUG-008 — LOW: Double-Quoted `KeyError` Message in 404 Error Envelope

- **Files & Lines:** `backend/app/main.py:80-91`, `backend/app/api/simulations.py:36` (and peer routers using `str(exc)` on `KeyError`)
- **Observed Live Output:**
  ```json
  {"error":{"code":"HTTP_404","message":"\"Simulation 'nonexistent-id-check' not found.\"","request_id":"req-d2e82d79515f"}}
  ```
- **Recommended Fix:** Pass `exc.args[0] if exc.args else str(exc)` (or raise a domain `NotFoundError`) so JSON messages do not contain literal escaped quotes.

---

## BUG-009 — LOW: `HEAD /api/v1/health` Returns `405` & Event Bus Reads In-Memory Only

- **Observations:**
  1. `curl -sI http://127.0.0.1:8000/api/v1/health` returns `HTTP/1.1 405 Method Not Allowed` (`allow: GET`). Standard HTTP health probes or uptime checks using `HEAD` will report the service unhealthy.
  2. `backend/app/api/agents.py:66` reads events from in-memory `railmind_service.event_bus.history(...)` (`max_history=3000`) rather than persisted `SimulationEventModel` rows, and `railmind_service.py:46` keeps live simulators purely in-memory (restarting uvicorn resets `sim-bij-default` to seed `42` rather than hydrating the latest SQLite snapshot).
- **Recommended Fix:** Add `@router.head("/health")` (or FastAPI `methods=["GET", "HEAD"]`), and document/implement DB fallback for event logs and simulator state if restart durability is required.

---

## BUG-010 — LOW: Misleading `PASS`/`REJECT` Badge on `Executed` Column & Truncated Event Bus Column

- **Files & Lines:**
  - `frontend/src/app/audit/page.tsx:289`
  - `frontend/src/app/agents/page.tsx:388-418`
- **Observations:**
  1. In `/audit`, the Recovery Plan Ledger table uses `<ValidationBadge passed={act.executed} />` under column header `Executed` — which renders `PASS` / `REJECT` instead of `EXECUTED` / `NOT RUN` (conflating validation verdict with execution state).
  2. In `desktop_agents.png`, the `Live Event Bus Log` table clips `SOURCE` values on the right (`simulation_engin`, `master_orchestra`) at `1440px` due to horizontal scrolling inside a 2-column card.
- **Recommended Fix:** Add a dedicated `ExecutionBadge` (`EXECUTED` / `BLOCKED` or `YES` / `NO`) for `act.executed`, and tighten column widths/wrapping or use a tooltip/full-width panel for the Event Bus Log.
