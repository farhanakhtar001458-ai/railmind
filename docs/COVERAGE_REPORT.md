# RailMind Backend Coverage Report

**Audit Date:** 2026-12-27 (UTC)  
**Command:** `.venv/bin/pytest --cov=app --cov-report=term-missing` (in `/home/antigravity/railmind/backend`)  
**Result:** `21 passed in 29.84s`  
**Total Statement Coverage:** **`80%`** (`5817` statements, `1184` missed)

## 1. Per-Module Coverage (Exact Output)

| Module | Stmts | Miss | Cover | Missing Lines |
| :--- | :---: | :---: | :---: | :--- |
| `app/__init__.py` | 1 | 0 | 100% | — |
| `app/agents/__init__.py` | 12 | 0 | 100% | — |
| `app/agents/execution_agent.py` | 130 | 55 | **58%** | 55-68, 71-81, 85-95, 105, 112-120, 123-131, 141-158, 171, 177, 183-187, 196-199 |
| `app/agents/infrastructure_agent.py` | 29 | 0 | 100% | — |
| `app/agents/network_agent.py` | 52 | 3 | 94% | 22, 104, 110 |
| `app/agents/orchestrator.py` | 192 | 24 | 88% | 78, 100, 121-122, 133-134, 140-141, 147-148, 154-155, 161-162, 170-171, 203-208, 219-225, 281-289 |
| `app/agents/passenger_agent.py` | 64 | 17 | 73% | 46, 50, 63, 71, 75-95 |
| `app/agents/physics_agent.py` | 46 | 3 | 93% | 43, 49, 61 |
| `app/agents/prediction_agent.py` | 27 | 0 | 100% | — |
| `app/agents/recovery_agent.py` | 64 | 16 | 75% | 33-37, 97-101, 114-117, 120, 128, 132 |
| `app/agents/research_agent.py` | 37 | 0 | 100% | — |
| `app/agents/timetable_agent.py` | 27 | 0 | 100% | — |
| `app/agents/verification_agent.py` | 23 | 5 | 78% | 37-50, 53 |
| `app/api/__init__.py` | 0 | 0 | 100% | — |
| `app/api/agents.py` | 45 | 23 | **49%** | 18-22, 43-46, 56-69, 80-81 |
| `app/api/analytics.py` | 48 | 6 | 88% | 23-24, 64-65, 102-103 |
| `app/api/disruptions.py` | 32 | 15 | **53%** | 18-24, 36, 47-54 |
| `app/api/health.py` | 20 | 2 | 90% | 24-25 |
| `app/api/infrastructure.py` | 15 | 2 | 87% | 21-22 |
| `app/api/network.py` | 15 | 2 | 87% | 23-24 |
| `app/api/research.py` | 46 | 18 | 61% | 22-32, 87, 92-119 |
| `app/api/scenarios.py` | 23 | 8 | 65% | 15-19, 34, 47-48 |
| `app/api/simulations.py` | 64 | 19 | 70% | 21-28, 37, 44-45, 55-56, 66-67, 86-87, 92-99 |
| `app/api/stations.py` | 12 | 2 | 83% | 19-20 |
| `app/api/trains.py` | 12 | 2 | 83% | 19-20 |
| `app/config.py` | 35 | 1 | 97% | 65 |
| `app/core/__init__.py` | 0 | 0 | 100% | — |
| `app/core/contracts.py` | 78 | 0 | 100% | — |
| `app/core/events.py` | 60 | 5 | 92% | 67, 72, 74, 86, 93 |
| `app/core/logging.py` | 18 | 2 | 89% | 18, 20 |
| `app/core/security.py` | 32 | 2 | 94% | 33, 35 |
| `app/core/state.py` | 286 | 1 | 99% | 250 |
| `app/core/versioning.py` | 15 | 4 | 73% | 21-24 |
| `app/data/__init__.py` | 4 | 0 | 100% | — |
| `app/data/corridor_bij.py` | 152 | 2 | 99% | 403, 414 |
| `app/data/generator.py` | 120 | 2 | 98% | 273, 436 |
| `app/data/validator.py` | 158 | 61 | 61% | 19, 28, 30, 34, 36, 38, 43-44, 50, 52, 56, 58, 62, 67, 69, 75, 77, 82, 84, 89, 91, 93, 95, 100, 103, 106, 110, 113, 118, 123, 125, 127, 129, 131, 133, 135, 137, 144-145, 147-155, 158-162, 166, 175, 178, 180, 185, 188, 192, 197, 202, 206, 210, 218, 220, 222 |
| `app/database/__init__.py` | 0 | 0 | 100% | — |
| `app/database/models.py` | 315 | 0 | 100% | — |
| `app/database/session.py` | 33 | 0 | 100% | — |
| `app/engine/__init__.py` | 9 | 0 | 100% | — |
| `app/engine/constraints.py` | 379 | 91 | 76% | 53, 56, 64, 70, 78, 91, 108, 121-127, 151, 184, 192, 209, 216, 262, 267, 281, 289, 297-303, 308, 313, 317, 355, 357, 412, 423, 430, 439, 442, 454, 463, 509, 512, 514, 517, 524, 534-568, 577, 584-585, 601, 645-651, 662-669, 685, 703, 711, 719, 727, 740, 747, 752, 765, 802, 814, 820, 860, 865 |
| `app/engine/graph.py` | 178 | 82 | **54%** | 73, 92, 95, 97, 104-108, 119-133, 145-186, 200-214, 232-245, 251-252, 258-259, 261, 269, 292-297 |
| `app/engine/infrastructure.py` | 357 | 210 | **41%** | 33, 41, 55, 58, 79, 87-88, 101, 105, 108, 132, 138-139, 141, 153-167, 172-182, 192-219, 237-239, 257-274, 281-296, 315-324, 351-356, 360, 367-391, 394, 404-473, 478-489, 494-510 |
| `app/engine/occupancy.py` | 51 | 6 | 88% | 51, 54, 57-59, 93 |
| `app/engine/optimizer.py` | 444 | 44 | 90% | 75, 78, 89, 95, 98, 105, 107, 166, 171, 173, 192, 196, 209, 213-224, 246, 304-305, 309-312, 314, 332, 567, 623, 679-696, 740-741, 766, 780 |
| `app/engine/passenger.py` | 57 | 4 | 93% | 29, 56, 60, 72 |
| `app/engine/physics.py` | 352 | 181 | **49%** | 55-56, 86-95, 108-110, 117, 128, 132, 138-144, 167, 173, 185, 194-195, 207-212, 225-274, 281-284, 290-291, 297-321, 327-330, 353-367, 384, 387, 391, 399, 410-413, 438-445, 451-504, 508-519, 542-549 |
| `app/engine/prediction.py` | 217 | 17 | 92% | 59, 62, 71, 73, 133, 171, 210, 306-308, 341, 348, 355, 409, 418, 427, 436 |
| `app/engine/propagation.py` | 110 | 20 | 82% | 25, 35, 48-49, 55-73, 109, 112 |
| `app/engine/simulator.py` | 177 | 56 | 68% | 90, 136-156, 164-178, 184-195, 200-201, 208, 210, 212, 219, 224, 239-247, 257-268, 303, 309, 372-392 |
| `app/engine/timetable.py` | 88 | 54 | **39%** | 12-21, 26-44, 52, 54, 62, 64, 77, 81, 87-94, 116-144, 149-157 |
| `app/learning/__init__.py` | 6 | 0 | 100% | — |
| `app/learning/environment.py` | 150 | 20 | 87% | 324, 352-357, 371-376, 391, 408-409, 411-414 |
| `app/learning/evaluation.py` | 54 | 2 | 96% | 47, 49 |
| `app/learning/memory.py` | 98 | 29 | 70% | 61, 66, 112, 117, 129, 166-177, 181-189, 193-200 |
| `app/learning/policies.py` | 156 | 11 | 93% | 72, 76, 81, 86, 128, 134, 148-149, 180, 316, 359 |
| `app/learning/training.py` | 76 | 3 | 96% | 75, 77, 132 |
| `app/main.py` | 60 | 9 | 85% | 46-47, 95, 109, 122, 136-138, 167 |
| `app/repositories/__init__.py` | 0 | 0 | 100% | — |
| `app/repositories/rail_repo.py` | 138 | 11 | 92% | 335, 355, 386, 498-529 |
| `app/schemas/__init__.py` | 0 | 0 | 100% | — |
| `app/schemas/api.py` | 76 | 1 | 99% | 64 |
| `app/services/__init__.py` | 0 | 0 | 100% | — |
| `app/services/railmind_service.py` | 242 | 31 | 87% | 36, 103-110, 117, 183, 203, 236-239, 293, 326, 328, 382, 385, 388-389, 573-613, 677-686 |
| **TOTAL** | **5817** | **1184** | **80%** | — |

## 2. Priority Coverage Gaps

1. **Safety / execution rejection branches (`execution_agent.py` 58%, `verification_agent.py` 78%, `orchestrator.py` 88%):** Add direct unit tests covering `HOLD_TRAIN`, `RELEASE_TRAIN`, `REASSIGN_PLATFORM`, `SET_SPEED_ADVISORY`, `INFEASIBLE`/`UNKNOWN` rejection, failed pre-commit recheck, and A8→A7 retry escalation (`retry_count = 1, 2`).
2. **Low-coverage core engines (`timetable.py` 39%, `infrastructure.py` 41%, `physics.py` 49%, `graph.py` 54%):** Expand unit coverage for grade-adjusted braking, timetable slack/conflict helpers, and point/signal interlocking edge cases.
3. **API error & listing paths (`api/agents.py` 49%, `api/disruptions.py` 53%, `api/research.py` 61%, `api/scenarios.py` 65%, `api/simulations.py` 70%):** Add contract tests for `POST /simulations`, `POST /simulations/{id}/reset`, `GET /agents`, `GET /events` (including invalid `event_type` 422), `GET /scenarios`, `GET /research/models`, `POST /research/models/train`, and `429` rate-limit enforcement (including verifying security headers on 429).
4. **Frontend automated tests:** No Jest/Vitest or Playwright CI suite exists in `frontend/package.json`. Adding `scripts/e2e_playwright.py` (with corrected route markers and `/audit` populated-state check) to CI would have caught BUG-001 before handoff.
