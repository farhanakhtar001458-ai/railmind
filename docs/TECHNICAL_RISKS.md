# RailMind — Technical Risk Register

| Risk ID | Area | Risk Description | Likelihood | Impact | Mitigation |
|---|---|---|---|---|---|
| R-01 | Data Honesty | Mistaking synthetic schedules/coordinates for official live Indian Railways feeds | Medium | High | Explicit `data_origin` & `coord_source` tags on every entity; UI banner "SIMULATED RESEARCH DATA"; separate attribution in `DATA_SOURCES.md` |
| R-02 | Optimization | OR-Tools CP-SAT timeout or infeasible conflict models during extreme disruptions | Medium | High | Explicit `max_time_in_seconds` limit, deterministic status reporting (`OPTIMAL`/`FEASIBLE`/`INFEASIBLE`/`UNKNOWN`), honest fallback reporting |
| R-03 | Multi-Agent | Infinite retry loops or hallucinated plans mutating state | Low | Critical | LangGraph explicit retry cap (`max_retries=2`), Pydantic contracts, deterministic validator underneath Agent 8, exclusive mutation in Agent 9 |
| R-04 | Concurrency | Stale candidate plan applied after disruption or clock step changes world state | Medium | High | Monotonic `state_version` verified on every execution; stale plans rejected with `HTTP 409` and logged |
| R-05 | RL Safety | Untrained or exploratory RL policy proposing unsafe routes/holds | Medium | Critical | Hard safety shield wraps `RailDispatchEnv.step()` and policy execution; invalid proposals rejected and penalized; deterministic fallback |
| R-06 | Map Rendering | External map tiles blocked in offline/sandboxed CI or mobile networks | High | Medium | Primary interactive digital twin uses precision geo-projected SVG over real BPL–ET–JBP lat/lon + optional GeoJSON export (zero external tile dependency) |
| R-07 | Deployment | Free-tier cloud hosts (Render/Postgres) sleeping, cold-starting, or unconnected credentials | High | Medium | Provide SQLite fallback, full Docker Compose, Render/Vercel manifests, clear documentation of unverified live cloud states |
| R-08 | DB Portability | PostgreSQL vs SQLite SQL dialect mismatch | Medium | Medium | Pure SQLAlchemy 2.0 ORM types (`JSON`, `DateTime(timezone=True)`, `ForeignKey`, `CheckConstraint`), tested on SQLite in CI + PG config ready |
| R-09 | Physics Fidelity | Simplified kinematic model mistaken for certified braking curve | Low | Medium | Document assumptions (`v = clamp(v + a·Δt, 0, v_max)`, stopping distance check) and disclaimer in API & UI |
| R-10 | Automation | Recurring maintenance agent making risky merges or leaking secrets | Low | High | Feature-branch PR-only workflow, concurrency locking, human approval gates, zero hardcoded secrets, GitHub Secrets only |
