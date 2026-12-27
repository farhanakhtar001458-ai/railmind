# RailMind — Research & Domain Synthesis Report

**Status:** Phase 1 Complete (2026-12-27)
**Corridor:** Bhopal–Itarsi–Jabalpur, Madhya Pradesh, India (West Central Railway Zone)
**Mode:** Research-grade simulation & decision-support prototype (NOT a certified railway interlocking or live control system)

---

## 1. Indian Railway Corridor Findings (Verified Public Facts vs. Synthetic Data)

### Publicly Verified Facts
- **Zone & Divisions:** Bhopal Junction (BPL), Rani Kamalapati (RKMP), Itarsi Junction (ET), and Jabalpur Junction (JBP) lie within the **West Central Railway (WCR)** zone headquartered at Jabalpur (Bhopal Division & Jabalpur Division).
- **Gauge & Electrification:** 1,676 mm (5 ft 6 in) broad gauge, fully electrified (25 kV AC OHE). Bhopal–Itarsi forms part of the Delhi–Chennai Grand Trunk ("Group A") main line (electrified 1988–89, operating speeds up to 130 km/h on upgraded stretches, 2–3 tracks with 4th line works reported in WCR EPC tender schedules).
- **Ghat Section:** Between **Budni (BNI)** and **Barkhera (BKA)** via **Midghat (MDG)** sits a well-known gradient ("ghat") section where WAG-5 banking locomotives historically assist heavy trains — a natural operational bottleneck for simulation.
- **Verified Reference Coordinates (Wikimedia / Wikidata / OSM):**
  - Bhopal Junction (BPL): `23.2672° N, 77.4130° E` (chainage ~843.325 km per WCR EPC tender schedule)
  - Rani Kamalapati (RKMP, formerly HBJ): `23.2216° N, 77.4401° E` (chainage ~837.100 km)
  - Itarsi Junction (ET): `22.6081° N, 77.7669° E` (`22°36′29″N 77°46′01″E`, chainage ~745.130 km; major 4-way hub connecting Delhi/Bhopal, Mumbai/Bhusawal, Nagpur, and Jabalpur/Prayagraj)
  - Jabalpur Junction (JBP): `23.1647° N, 79.9511° E` (`23°09′53″N 79°57′04″E`, NSG-1 station, WCR HQ)
- **Verified Station Order:**
  - **Bhopal → Itarsi (~98.2 km by WCR chainage; timetable quotes vary 86–96 km):** BPL → RKMP → Misrod (MSO) → Mandideep (MDDP) → Obaidullaganj (ODG) → Barkhera (BKA) → Midghat (MDG) → Budni (BNI) → Narmadapuram (NDPM, formerly Hoshangabad) → Powarkhera (PRKD) → Itarsi Jn (ET).
  - **Itarsi → Jabalpur (~245–254 km per public timetables such as Train 22188 Intercity Exp showing ET→JBP ≈ 245–254 km):** ET → Bagratawa (BGTA) → Guramkhedi (GMD) → Sohagpur (SGP) → Sobhapur (SXF) → Pipariya (PPI) → Bankhedi (BKH) → Salichauka Road (SCKR) → Gadarwara (GAR) → Bohani (BNE) → Kareli (KY) → Narsinghpur (NU) → Ghatpindrai (GPC) → Belkhera (BELD) → Shridham (SRID) → Madan Mahal (MML) → Jabalpur Jn (JBP).
  - **Note on Signalling (Indian Railways Public Refs):** Absolute Block vs. Automatic Block Signalling (ABS), 4-aspect colour-light MACL signals (fail-safe "right-side failure" to RED), Track Circuits & Block Proving Axle Counters (BPAC), ~120 m overlap assumption.

### Strictly Synthetic Parameters (Documented & Labelled)
- Exact intermediate station coordinates (interpolated along corridor geometry where Wikipedia coordinates were not retrieved) are tagged `coord_source: "synthetic_interpolated"`.
- Block-section sub-divisions, track-circuit IDs, point/crossover layouts, exact platform counts/lengths beyond general hub scale, train schedules, rolling-stock accel/decel curves, passenger O–D matrices, transfer windows, and weather/failure events are **100% synthetic** (`data_origin: "synthetic_research_v1"`, default seed `42`).
- **Zero fabrication policy:** Real Indian Railways train numbers/live schedules are NOT presented as live feeds. Services use synthetic research IDs (e.g., `EXP-101`, `SF-202`, `PASS-303`, `FRT-401`) inspired by regional express, superfast, passenger, and freight archetypes.

---

## 2. Digital Twin & Simulation Architecture Research
- **Hybrid Physics + Timetable Approach:** Bounded discrete time-step kinematic simulation (`Δt = 10 s` default inside simulation engine, configurable) coupled with discrete-event triggers (block entry/release, station arrival/departure, disruption injection, agent invocation).
  - Equations: `v(t + Δt) = clamp(v(t) + a·Δt, 0, v_eff)` and `x(t + Δt) = x(t) + v(t)·Δt + 0.5·a·(Δt)²`, with stopping distance check `d_stop = v² / (2·b_service)` and speed cap `v_eff = min(train.max_speed, section.speed_limit, restriction_cap, weather_cap)`.
  - Not a certified EN 50126 / RDSO braking curve.
- **State Authority & Versioning:** Authoritative immutable-snapshot-per-version `SimulationState` with monotonic `state_version: int`. Every candidate action carries `base_state_version`; stale actions are deterministically rejected with conflict errors.
- **Reproducibility:** Dedicated `numpy.random.Generator` / `random.Random(seed)` passed explicitly into synthetic event generators and stochastic disruption modules. No hidden global RNG.

---

## 3. Multi-Agent AI Research (LangGraph)
- **Installed version:** `langgraph 1.3.6` using `StateGraph(TypedDict)`, explicit nodes, conditional edges, and bounded retry counters (`max_retries = 2`).
- **Architecture:** Hierarchical 10-agent explicit state machine coordinated by `MasterOrchestrator`.
- **LLM Independence:** Every specialist computes metrics and constraints deterministically in Python. An optional LLM explanation layer can enrich human-readable narratives when `LLM_API_KEY` is configured; without it, structured deterministic rationales execute cleanly with zero external calls.
- **Safety Boundary:** Only `ExecutionAgent` (Agent 9) mutates simulation state, and ONLY after `SafetyVerificationAgent` (Agent 8) passes the independent deterministic validator (`engine/constraints.py`).

---

## 4. Operations Research (OR-Tools CP-SAT)
- **Installed version:** `ortools 9.15.6755` (`ortools.sat.python.cp_model`).
- **Formulation:** Flexible railway rescheduling formulated with integer departure-delay variables (`IntVar`), interval variables (`NewOptionalIntervalVar` / `NewIntervalVar`), `AddNoOverlap` on single-track/block resources and platform occupancy, precedence constraints across consecutive stops, minimum headway separations, and availability exclusion for blocked infrastructure.
- **Objective (Multi-objective integer-scaled cost):**
  `J(x) = w_delay · D(x) + w_pax · P(x) + w_conflict · C(x) + w_reroute · R(x)`
  Hard constraints (safety invariants, no overlap, unavailable infrastructure, platform length/compatibility) are NEVER relaxed into soft penalties.
- **Honest Status Reporting:** Exact CP-SAT statuses mapped faithfully (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`). No fake optimality claims.

---

## 5. Reinforcement Learning Research (Gymnasium)
- **Installed version:** `gymnasium 1.4.0` (inspired by Flatland-RL Vehicle Rescheduling Problem literature, Mohanty et al. 2020, arXiv:2012.05893).
- **Environment:** `RailDispatchEnv(gym.Env)` with normalized continuous observation space (active delays, blocked-section flags, junction congestion, passenger load ratios, normalized clock) and discrete action space (0: hold/no-op, 1: prioritize highest passenger load, 2: prioritize minimum slack express, 3: reroute via loop/bypass, 4: throttle/pace headway, 5: trigger CP-SAT repair).
- **Safety Shield:** Every RL action passes through the deterministic invariant checker before state transition; invalid proposals receive a heavy negative reward penalty and fall back to safe hold.
- **Honest Training:** Ships with a reproducible pure-NumPy linear contextual Q / policy-gradient trainer (`learning/training.py`) that trains and evaluates on separate train/eval seeds and persists model artifacts separately from production simulation runs. Optional `stable-baselines3` PPO integration is documented for GPU/extended training environments.

---

## 6. Full-Stack & Deployment Research
- **Backend:** Python 3.12 + FastAPI 0.169 + Pydantic v2 + SQLAlchemy 2.1 + Alembic + SQLite (local zero-dependency fallback) / PostgreSQL (production via `psycopg[binary]`).
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS v4 + Recharts + React Flow (`@xyflow/react`) + custom interactive SVG/Geo-projected Corridor Digital Twin (and optional MapLibre GL toggle with keyless dark basemap fallback so offline/restricted egress renders crisply with zero broken tiles!).
- **CI/CD & Cloud:** GitHub Actions workflows for PR validation, main CI, scheduled health check, regression tests, and daily maintenance; deployment manifests for Vercel (frontend), Render (backend), and PostgreSQL (`docker-compose.yml`). Live cloud deployments require connecting Vercel/Render credentials (not connected in this session).
