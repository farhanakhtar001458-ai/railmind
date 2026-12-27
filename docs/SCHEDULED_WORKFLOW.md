# RailMind — Scheduled Workflows & Timezone Conversion Guide

GitHub Actions evaluates **every** `on.schedule[].cron` expression strictly in **UTC (Coordinated Universal Time)**.

## 1. Accurate Timezone Conversion (`06:00 Asia/Kolkata` → UTC)

India Standard Time (`IST`, IANA timezone `Asia/Kolkata`) is **UTC+05:30** year-round and **does not observe Daylight Saving Time (DST)**.

| Calculation Step | Time |
|---|---|
| Target local schedule | `06:00:00 IST` (`Asia/Kolkata`, UTC+05:30) |
| Subtract UTC offset | `06:00 - 05:30` |
| Resulting UTC time | **`00:30:00 UTC`** |
| GitHub Actions cron expression | **`30 0 * * *`** |

Cron field breakdown for `30 0 * * *`:
- `30` — minute `30`
- `0` — hour `00` (midnight UTC hour)
- `*` — every day of month (1–31)
- `*` — every month (1–12)
- `*` — every day of week (0–6)

Verification cross-check:
- `00:30 UTC + 05:30 = 06:00 IST` (exact, no DST drift across summer or winter).

## 2. All Scheduled Workflows

| Workflow | Cron (UTC) | UTC Run Time | IST (`Asia/Kolkata`) Run Time | Purpose |
|---|---|---|---|---|
| `.github/workflows/healthcheck.yml` | `0 */6 * * *` | `00:00`, `06:00`, `12:00`, `18:00` | `05:30`, `11:30`, `17:30`, `23:30` | Probe live `BACKEND_HEALTH_URL` and `FRONTEND_URL` (skips cleanly if unset) |
| `.github/workflows/regression.yml` | `0 20 * * *` | `20:00` | `01:30` (next day) | Run nightly synthetic deterministic `pytest` suite + `seed=42` reproducibility check + artifact upload |
| `.github/workflows/daily-maintenance.yml` | `30 0 * * *` | `00:30` | **`06:00`** | Daily repo/PR/CI/security audit, verification checks, Markdown report artifact |

## 3. GitHub Actions Scheduler Caveats

1. **Best-Effort Dispatch Delay:** GitHub Actions cron schedules can start several minutes after the exact minute (especially near top-of-hour `:00` slots; `:30` tends to be less congested than `:00`, though delays of 5–20+ minutes can still occur under high platform load).
2. **Default Branch Only:** Scheduled workflows only execute from the repository's **default branch** (`main`). Pushing workflow files to a feature branch will not trigger cron runs.
3. **60-Day Inactivity Auto-Disable:** On public repositories, GitHub automatically disables scheduled workflows after 60 days with no repository commits. Re-enable manually via **Actions → Workflow → Enable workflow** if paused.
4. **Concurrency & Overlap Protection:**
   - All three scheduled workflows use `cancel-in-progress: false` inside dedicated `concurrency.group` locks (`railmind-healthcheck`, `railmind-regression`, `railmind-daily-maintenance`).
   - If a run is already executing when another is triggered (e.g., manual `workflow_dispatch` near `06:00 IST`), GitHub queues at most one pending run instead of aborting the active run.
5. **Manual Triggering (`workflow_dispatch`):** Every scheduled workflow supports manual runs from the GitHub **Actions** tab or `gh workflow run <file>.yml`.
