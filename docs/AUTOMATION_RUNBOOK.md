# RailMind — Automation & Operations Runbook

Operational guide for activating, configuring, pausing/resuming, securing, and troubleshooting RailMind CI/CD, scheduled automation, and cloud deployments.

---

## 1. Repository Variables & Secrets Setup

Configure these under **GitHub Repository → Settings → Secrets and variables → Actions**. **Never commit secret values to Git.**

| Name | Type | Required? | Used By | Example / Notes |
|---|---|---|---|---|
| `BACKEND_HEALTH_URL` | Variable (or Secret) | Optional | `healthcheck.yml` | `https://railmind-api.onrender.com/api/v1/health` (if unset, workflow skips cleanly) |
| `FRONTEND_URL` | Variable (or Secret) | Optional | `healthcheck.yml` | `https://railmind.vercel.app` (if unset, workflow skips cleanly) |

> `GITHUB_TOKEN` is automatically provisioned by GitHub Actions with the read-only permissions declared in each workflow YAML.

### Cloud Environment Variables (Configured Outside Git)

**Render (`railmind-api` web service — see `render.yaml`):**
- `DATABASE_URL` — auto-linked via `fromDatabase` to `railmind-db`. Note: Render provides `postgresql://...` (or `postgres://...`); `render.yaml`'s `dockerCommand` automatically rewrites the prefix to `postgresql+psycopg://...` for SQLAlchemy 2.x + `psycopg` v3 and binds `--port "${PORT:-8000}"`.
- `CORS_ORIGINS` (`sync: false`) — exact comma-separated Vercel origin(s), e.g. `https://railmind.vercel.app` (no trailing slash, no `*`).
- `LLM_PROVIDER`, `LLM_API_KEY` (`sync: false`) — optional. Leave unset for 100% offline deterministic simulation.

**Vercel (frontend — see `vercel.json`):**
- `NEXT_PUBLIC_API_URL` — public HTTPS base URL of the Render backend (e.g. `https://railmind-api.onrender.com`). Because `NEXT_PUBLIC_*` vars are **inlined at build time**, trigger a frontend redeploy whenever this URL changes.

---

## 2. Pause, Resume, and Manually Run Workflows

### Via GitHub UI
1. Open **Actions** tab.
2. Select the workflow (e.g., `Daily Autonomous Maintenance (06:00 IST)`).
3. Click **`...` → Disable workflow** to pause, or **Enable workflow** to resume.
4. Click **Run workflow** to trigger an on-demand `workflow_dispatch` run (`daily-maintenance.yml` defaults to `dry_run: true`; `regression.yml` defaults to `seed: "42"`).

### Via GitHub CLI (`gh`)
```bash
# List workflows and states
gh workflow list

# Pause / resume daily maintenance
gh workflow disable daily-maintenance.yml
gh workflow enable daily-maintenance.yml

# Trigger manual runs
gh workflow run daily-maintenance.yml -f dry_run=true
gh workflow run regression.yml -f seed=42
gh workflow run healthcheck.yml
```

### Emergency Pause
If a scheduled workflow misbehaves or fails repeatedly:
1. Disable the workflow immediately (`gh workflow disable <file>.yml`).
2. Cancel any stuck run: `gh run list --status in_progress` → `gh run cancel <run-id>`.
3. Inspect uploaded artifacts (`reports/` or `backend/reports/`) before re-enabling.

---

## 3. Human-Approval Gates (Enforced Policy)

| Operation | Automated? | Approval Required |
|---|---|---|
| PR lint / tests / build / audit (`ci.yml`) | Yes | Automated check only |
| Main branch CI + Postgres 16 check + Docker build (`main.yml`) | Yes | Automated check only (`push: false`) |
| Daily audit & report (`daily-maintenance.yml`) | Yes (read-only) | Never pushes or merges |
| Merging any PR into `main` | **No** | Human reviewer + branch protection rule |
| Deploying backend to Render (`render.yaml`) | **No** (`autoDeploy: false`) | Manual trigger in Render dashboard |
| Promoting/configuring production secrets & CORS | **No** | Repository / cloud admin approval |
| Dependency upgrades & vulnerability fixes | **No** | Human-reviewed PR |

**Recommended GitHub Branch Protection on `main`:**
- Require pull request before merging (at least 1 approving review).
- Require status checks from `ci.yml` (`Validate YAML & Compose Config`, `Backend Lint, Tests & Audit`, `Frontend Lint, Typecheck, Build & Audit`).
- Block force pushes and branch deletions.

---

## 4. Free-Tier Render & Database Limitations

| Limitation | Impact | Mitigation |
|---|---|---|
| **Render Free Web Service Sleep** | Spins down after ~15 min idle; first request experiences **30–60 s cold start** | `healthcheck.yml` retries up to 3× (`--max-time 35`, 20 s backoff). Note: 6-hourly checks do **not** keep free Render warm continuously — upgrade to `starter` for always-on hosting. |
| **Render Free PostgreSQL Expiry** | Free Postgres instances expire after **30 days** unless upgraded | Use Docker Compose PostgreSQL locally or upgrade to `basic-256mb` before long-lived demos/deployments. |
| **Ephemeral Container Disk** | Trained RL model files in `/app/artifacts/models` reset on redeploy on free Render web services | Locally, `docker-compose.yml` mounts named volume `railmind_models`. On Render, add a Persistent Disk (paid tier) or retrain deterministically with `seed=42`. |
| **In-Memory Rate Limiter & State** | Single-worker `uvicorn` state does not scale horizontally across multiple replicas | Run a single backend instance on Render free/starter tier; migrate state/rate-limiting to Redis before multi-replica scaling. |

---

## 5. Security Hardening Follow-Ups

1. **Commit-SHA Pinning:** After pushing to GitHub, consider pinning all third-party actions (`actions/checkout`, `setup-python`, `setup-node`, `upload-artifact`, `docker/*`) to immutable 40-char commit SHAs (with Renovate/Dependabot maintaining updates).
2. **Audit Gate Promotion:** `pip-audit` and `npm audit` currently report findings without failing PR builds (`continue-on-error: true` in `ci.yml`). Once baseline lockfiles are clean, remove `continue-on-error: true` to enforce hard failure on high/critical CVEs.
3. **Full CSP Header Tuning:** `vercel.json` currently sets a non-breaking baseline `Content-Security-Policy: frame-ancestors 'none'; base-uri 'self'; object-src 'none'`. After verifying live production Next.js hydration, `@xyflow/react`, Recharts SVGs, and the final API domain, add a tested `script-src` / `connect-src` policy (start with `Content-Security-Policy-Report-Only`).
4. **Secret Rotation:** If a secret is ever flagged by `daily-maintenance.yml`, **immediately revoke and rotate** it at the provider, remove it from Git history (e.g. `git filter-repo`), and update GitHub/Render/Vercel secrets.

---

## 6. Local Verification Checklist

```bash
# 1. Validate YAML & JSON configs
backend/.venv/bin/python -c "import yaml, pathlib; [yaml.safe_load(open(f)) for f in [*pathlib.Path('.github/workflows').glob('*.yml'), 'render.yaml', 'docker-compose.yml']]; print('YAML OK')"
python3 -m json.tool vercel.json > /dev/null && echo "vercel.json OK"

# 2. Validate Docker Compose syntax
docker compose config --quiet && echo "Compose OK"

# 3. Run full stack locally with Docker Compose
docker compose up --build
# Backend health:  http://localhost:8000/api/v1/health
# Frontend UI:     http://localhost:3000
```
