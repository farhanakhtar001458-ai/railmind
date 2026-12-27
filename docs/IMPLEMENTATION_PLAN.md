# RailMind — Implementation Plan, Task Board & Test Strategy

## Prioritized Task Board

| ID | Priority | Workstream | Specialist | Deps | Acceptance Criteria | Status |
|---|---|---|---|---|---|---|
| T-01 | P0 | Corridor dataset (21 stations, UP/DN tracks, blocks, junctions, platforms, signals, points, 16 trains, 100+ stops, pax demand) | `railmind-sim-engine` | Phase 1 | Deterministic seed=42, validator passes, synthetic tags present | Pending |
| T-02 | P0 | Core state, versioning, in-process typed event bus, structured logging & security helpers | `railmind-sim-engine` | T-01 | Monotonic `state_version`, stale action rejection, 11+ typed events | Pending |
| T-03 | P0 | Digital Twin engines: NetworkX graph, infrastructure/occupancy, hybrid kinematic physics, timetable, passenger impact, disruption & propagation | `railmind-sim-engine` | T-02 | Speed clamp, stopping distance, dwell, headway/block conflicts, pause/resume, exact seed determinism | Pending |
| T-04 | P0 | Hard safety invariant validator (`constraints.py`) | `railmind-opt-rl-ai` | T-02 | Rejects double occupancy, unavailable entry, bad platform, route conflict, stale version, invalid sequence | Pending |
| T-05 | P0 | OR-Tools CP-SAT optimizer + baseline delay predictor + scikit-learn predictor | `railmind-opt-rl-ai` | T-03, T-04 | Honest solver status (`OPTIMAL`/`FEASIBLE`/`INFEASIBLE`/`UNKNOWN`), objective `J(x)`, held-out MAE/RMSE | Pending |
| T-06 | P0 | LangGraph 10-agent hierarchical orchestrator + Pydantic contracts + exclusive Agent 9 mutator | `railmind-opt-rl-ai` | T-04, T-05 | All 10 agents run offline without LLM, retry cap, audit trail, Agent 8 rejects invalid plans | Pending |
| T-07 | P1 | Gymnasium `RailDispatchEnv` + safety shield + reproducible RL trainer + research memory similarity retrieval | `railmind-opt-rl-ai` | T-03, T-04 | Train/eval seed separation, zero hard-constraint bypass, deterministic fallback | Pending |
| T-08 | P0 | SQLAlchemy 27-table schema + Alembic initial migration + repositories + services (incl. Counterfactual Comparison) | Main/Backend | T-02, T-06 | Clean SQLite/PG init, append-only history, zero-baseline safe `Improvement (%)` | Pending |
| T-09 | P0 | FastAPI `/api/v1` full endpoint suite + validation + error envelopes + CORS + security headers + rate limiting | Main/Backend | T-08 | All required endpoints return validated schemas, `404`/`409`/`422` handled cleanly | Pending |
| T-10 | P0 | Next.js Command Center + 10 interactive screens (Digital Twin map, Train Lab, Infra Control, Disruption Sim, Agent Activity Flow, Recovery Comparison, Passenger Intel, Research Lab, Audit/Explainability) | `railmind-frontend` | T-09 | Zero hardcoded fake metrics, WCAG AA contrast, icon+text state, mobile+desktop responsive, builds cleanly | Pending |
| T-11 | P0 | Full test pyramid: Pytest unit/integration/API/invariant/agent/RL/determinism + Playwright E2E full scenario | `railmind-qa-security` | T-09, T-10 | All core tests green, console/network clean, coverage & bug reports generated | Pending |
| T-12 | P1 | Dockerfiles, `docker-compose.yml`, `render.yaml`, `vercel.json`, GitHub Actions CI/CD + scheduled workflows + automation runbook | `railmind-devops-docs` | T-10 | Valid YAML, non-root Dockerfiles, concurrency-locked daily workflow, honest deployment status | Pending |
| T-13 | P1 | End-to-end demo run + daily journal + final QA/security signoff | All | T-11, T-12 | Reproducible Bhopal–Itarsi demonstration executed and recorded | Pending |

## API Contract Base (`/api/v1`)

- `GET /health` — DB status, engine readiness, dataset version, LLM mode (`offline_deterministic` / `llm_enhanced`)
- `GET /network` — Stations, track sections, junctions, GeoJSON FeatureCollection, graph stats
- `GET /stations`, `GET /trains`, `GET /infrastructure` — Detailed entities with live occupancy
- `GET /disruptions`, `POST /disruptions`, `GET /disruptions/{id}` — List, inject (validates entity & bounds), inspect
- `POST /simulations`, `GET /simulations`, `GET /simulations/{id}`
- `POST /simulations/{id}/start|pause|resume|step|reset`
- `POST /simulations/{id}/execute-agents` — Runs 10-agent LangGraph pipeline (optional disruption ID / strategy)
- `GET /simulations/{id}/agents`, `GET /simulations/{id}/events`, `GET /simulations/{id}/audit`
- `GET /simulations/{id}/scenarios`, `POST /simulations/{id}/compare` — Runs Baseline vs Conservative vs Optimized (CP-SAT) vs RL Policy on cloned identical snapshot
- `GET /research/experiments`, `POST /research/experiments`, `GET /research/metrics`, `GET /research/models`, `POST /research/models/train`
- `GET /analytics/network`, `GET /analytics/passengers`, `GET /analytics/delays`

## Test Strategy Summary

1. **Invariant & Safety Tests:** invalid station/train ID, negative delay, invalid timetable sequence, incompatible platform allocation, duplicate occupancy, unavailable section entry, stale `state_version`, invalid recovery plan rejection, infeasible solver handling, RL constraint shield.
2. **Physics & Determinism Tests:** speed clamp, braking distance stop, dwell transition, pause/resume continuity, identical seed=42 hash equality across two independent runs.
3. **API & DB Tests:** full lifecycle, error envelopes, persistence across reload, zero-baseline improvement formula.
4. **Multi-Agent Tests:** 10-agent output contracts, retry limit, Agent 8 rejection path, exclusive mutation check, offline zero-LLM execution.
5. **E2E Browser Tests:** Playwright against live FastAPI + Next.js covering all 10 screens, interactive disruption injection → agent run → comparison → reload persistence, desktop (`1440x900`) and mobile (`390x844`) layouts.
