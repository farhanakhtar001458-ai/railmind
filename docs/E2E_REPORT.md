# RailMind Playwright E2E & Responsive Verification Report

**Audit Date:** 2026-12-27 (UTC)  
**Script:** `/home/antigravity/railmind/scripts/e2e_playwright.py` (`python3` + Playwright + `/usr/bin/google-chrome`)  
**Raw Results:** `/home/antigravity/railmind/reports/e2e_results.json`  
**Screenshots:** `/home/antigravity/railmind/reports/screenshots/`  
**Overall Verdict:** **FAIL** (1 genuine critical runtime crash on `/audit` after agent workflow execution; 3 test-script marker mismatches verified manually/programmatically)

## 1. Desktop Route Load Matrix (`1440x900`)

All 10 routes loaded with HTTP `200`, **0 console errors**, **0 console warnings**, **0 page errors**, **0 HTTP >= 400 responses**, **0 failed network requests**, **0 `API Offline` / `[role="alert"]` banners**, and **0 horizontal overflow (`scrollWidth = 1440, innerWidth = 1440`)** on initial clean state.

| Route | HTTP | Load (ms) | Console/Page Err | HTTP >= 400 | Overflow | Initial Marker Check | Audit Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `/` | 200 | 2098.2 | 0 / 0 | 0 | 1440/1440 | `BPL`, `ET`, `JBP` pass; `'21'` absent | Script mismatch: `/` displays `0/16` trains & `128` blocks; station count `21` renders on `/digital-twin` |
| `/digital-twin` | 200 | 1686.0 | 0 / 0 | 0 | 1440/1440 | `BPL`, `ET`, `JBP` pass | Renders `21` stations, `47` sections, `5` ghat segments, `16` trains |
| `/trains` | 200 | 1624.7 | 0 / 0 | 0 | 1440/1440 | `'EXP-101'` absent | Script mismatch: UI renders `service_code` (`12181`) & name (`Bhopal-Jabalpur Express`), not internal ID `EXP-101` |
| `/infrastructure` | 200 | 1644.8 | 0 / 0 | 0 | 1440/1440 | `SEC-`, `BLK-` pass; `'PF-'` absent on default tab | Script mismatch: `PF-*` renders after clicking `Platforms` tab (`62` platforms verified) |
| `/disruptions` | 200 | 1605.3 | 0 / 0 | 0 | 1440/1440 | `Midghat UP Track-Circuit Failure` pass | Presets & custom builder render cleanly |
| `/agents` | 200 | 1667.0 | 0 / 0 | 0 | 1440/1440 | `Orchestration Topology` pass | React Flow DAG renders cleanly |
| `/recovery` | 200 | 1550.0 | 0 / 0 | 0 | 1440/1440 | `Recovery Comparison` pass | Empty state prior to running counterfactual suite |
| `/passengers` | 200 | 1792.6 | 0 / 0 | 0 | 1440/1440 | `Passenger` pass | Clean load |
| `/research` | 200 | 2873.7 | 0 / 0 | 0 | 1440/1440 | `Research` pass | Slowest load due to uncached ~2.03s `GET /api/v1/research/metrics`; displays Baseline/Ridge/GBR metrics (`MAE 4.028 / 1.629 / 1.709`) |
| `/audit` | 200 | 1571.7 | 0 / 0 | 0 | 1440/1440 | `Explainability & Audit` pass | **Only passed when `agent_runs` was empty** — crashes once populated (see Step 5 below) |

## 2. Full Interactive End-to-End Scenario

| Step | Action | Result | Observed Evidence |
| :---: | :--- | :---: | :--- |
| 1 | Header controls: click `Start`, then `Step +5`, then `Pause` on `/` | **PASS** | Clock advanced `00:00:00` → `00:00:50`; state version bumped `v1` → `v9`. Zero console/page/HTTP errors. |
| 2 | `/disruptions`: click `Inject Only` on `Midghat UP Track-Circuit Failure` (`PRESET-INFRA-MDG-TC-FAIL`) | **PASS** | `Logged Disruptions (1)`, header badge updated to `1 disr`, `Latest Propagation Summary` rendered, `BLK-SEC-BKA-MDG-UP-1` shown. Zero errors. |
| 3 | `/agents`: click `Run 10-Agent Workflow` | **PASS** | `POST /execute-agents` returned `200 OK` (`arun-4eb7c40efe`, `llm_mode: "offline_deterministic"`, `status: "COMPLETED"`, `retries: 0`, `251.48 ms`). All 10 agents (`network_agent` through `research_agent`) and `Latest Candidate Plan · plan-20d2f98245` (`OPTIMAL`, `PASS`, `executed: true`) rendered. Zero errors. |
| 4 | `/recovery`: click `Run Counterfactual Suite` | **PASS** | `POST /compare` returned `200 OK` (`exp-86257f709d`, `base_state_version: 9`). All 4 strategies rendered with honest `OPTIMAL` solver statuses, `PASS` safety badges, and `—` for `Improve %` (zero baseline cost). Zero errors. |
| 5 | `/audit`: navigate & `page.reload()` to verify persistence | **FAIL (CRITICAL)** | Unhandled `pageerror`: `Cannot read properties of undefined (reading 'slice')` (×2). Next.js rendered white error boundary `"This page couldn't load"`. Backend DB **did** persist `arun-4eb7c40efe`, recovery action, and validations, confirmed via `curl /api/v1/simulations/sim-bij-default/audit`! Root cause: `audit/page.tsx:318,320` reads `r.id`, backend returns `r.agent_run_id` (BUG-001). |

### Step 4 Counterfactual Strategy Results (`v9`, seed `42`, horizon `30` steps)

| Strategy | Solver Status | Safety Passed | Actions Applied/Count | Total Delay (min) | Obj Cost | Improve % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline` | `OPTIMAL` | `true` | `0/1` | `0.00` | `0.00` | `—` |
| `conservative` | `OPTIMAL` | `true` | `1/1` | `0.00` | `0.00` | `—` |
| `optimized` | `OPTIMAL` | `true` | `3/3` | `0.00` | `2.00` | `—` |
| `rl` | `OPTIMAL` | `true` | `3/3` | `0.00` | `2.00` | `—` |

> [!NOTE]
> See BUG-007 regarding `optimized` / `rl` trade-off text citing `"Est delay 16.1 min"` while the 30-step rollout produced `0.00m` total delay and `2.00` reroute penalty cost.

## 3. Mobile Responsive Check (`390x844`)

| Route | HTTP | `scrollWidth` | `innerWidth` | Overflow | Console/Page/HTTP Err |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `/` | 200 | `390` | `390` | No (`false`) | 0 / 0 / 0 |
| `/digital-twin` | 200 | `390` | `390` | No (`false`) | 0 / 0 / 0 |
| `/agents` | 200 | `390` | `390` | No (`false`) | 0 / 0 / 0 |
| `/recovery` | 200 | `390` | `390` | No (`false`) | 0 / 0 / 0 |

## 4. Populated-State Follow-Up Verification

After Step 4 persisted experiment `exp-86257f709d`, scenarios, and agent run `arun-4eb7c40efe`, a targeted Playwright re-check confirmed:
- `/research`: `len=2141`, `0` console/page/HTTP errors, `Experiment History (1): True`
- `/agents`: `len=3602`, `0` console/page/HTTP errors
- `/passengers`: `len=2016`, `0` console/page/HTTP errors
- `/trains`: `len=3191`, `0` console/page/HTTP errors (`12181: True`, `Bhopal-Jabalpur: True`, `EXP-101: False`)
- `/infrastructure`: `len=7889`, `0` console/page/HTTP errors (`Platforms (62): True`, `PF-` visible after clicking `Platforms` tab)
- `/audit`: **`len=70`, `page_err=["Cannot read properties of undefined (reading 'slice')"]`, error boundary rendered = `True`**

## 5. Captured Screenshots

All 8 screenshots were captured into `/home/antigravity/railmind/reports/screenshots/` and visually inspected:
- `desktop_home.png` (`226,835` bytes) — clean layout, crisp CTC dark-mode styling, `21` stations plotted cleanly
- `desktop_digital_twin.png` (`445,477` bytes) — full corridor map + 47-row track section inventory table
- `desktop_agents.png` (`360,699` bytes) — all 10 agents & DAG visible; spotted minor `REJECT LOOP` edge label overlap against node `A7` (BUG-003) and right-edge truncation of `SOURCE` in Live Event Bus Log (BUG-010)
- `desktop_recovery.png` (`236,099` bytes) — grouped bar chart, 4-strategy comparison table, trade-off cards, and 4 saved scenario rows
- `desktop_audit.png` (`17,139` bytes) — **white Next.js error boundary `"This page couldn't load"`** (BUG-001)
- `desktop_research.png` (`184,888` bytes) — experiment builder, RL trainer, and held-out ML benchmark table (`baseline`/`ridge`/`gbr`)
- `mobile_home.png` (`229,731` bytes) — zero horizontal overflow, clean vertical stacking, live Midghat alert & 10-agent feed
- `mobile_digital_twin.png` (`267,954` bytes) — zero horizontal overflow; table scrolls inside wrapper container

## 6. Script Exit Summary

`scripts/e2e_playwright.py` exited with code `1` listing 4 failures:
1. `Desktop /: missing data markers ['21']` (test marker placement mismatch)
2. `Desktop /trains: missing data markers ['EXP-101']` (test marker mismatch; UI shows `12181`)
3. `Desktop /infrastructure: missing data markers ['PF-']` (test marker mismatch; `PF-` is under `Platforms` tab)
4. **`Scenario step 5 failed: runs=0, actions=0, matrix=False, vals=False` (GENUINE CRITICAL BUG — BUG-001)**
