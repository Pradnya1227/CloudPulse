# CloudPulse – DevOps, CI/CD & Infrastructure Guide

This document describes the CI pipelines, containerization architecture, Terraform Infrastructure as Code, and environment separation for **CloudPulse**.

---

## 1. CI/CD Workflows (`.github/workflows/`)

Five modular GitHub Actions workflows validate code quality, tests, builds, containers, and IaC on pushes and pull requests (`push` to `main`/`master`, `pull_request`, and `workflow_dispatch`):

| Workflow File | Trigger Paths | Steps & Checks |
|---|---|---|
| [backend-ci.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/.github/workflows/backend-ci.yml) | `backend/**` | Python 3.13 + pip cache -> `pip install -r requirements.txt` -> `ruff check app tests alembic` -> `pytest tests -v` |
| [agent-ci.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/.github/workflows/agent-ci.yml) | `agent/**` | Python 3.13 + pip cache -> `pip install -r requirements.txt` -> `ruff check cloudpulse_agent main.py tests` -> `pytest tests -v` |
| [frontend-ci.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/.github/workflows/frontend-ci.yml) | `frontend/**` | Node 22 + npm cache -> `npm ci` -> `npm run typecheck` -> `npm run lint` -> `npm test` -> `npm run build` |
| [docker-ci.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/.github/workflows/docker-ci.yml) | `backend/**`, `frontend/**`, `monitoring/**`, `docker-compose.yml` | Docker Buildx + GHA layer cache -> `docker compose config --quiet` -> build `backend` and `frontend` images (`push: false`) |
| [terraform-ci.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/.github/workflows/terraform-ci.yml) | `terraform/**` | `terraform fmt -check -recursive` -> `terraform init -backend=false` -> `terraform validate` |

---

## 2. Docker Image Build Process

### Backend ([backend/Dockerfile](file:///d:/Documents/Pradnya_Projects/CloudPulse/backend/Dockerfile))
- **Multi-stage build:** Stage 1 (`python:3.12-slim`) creates `/opt/venv` and installs pinned ranges from `requirements.txt` with `--no-cache-dir`; Stage 2 copies only `/opt/venv`, `alembic.ini`, `alembic/`, `app/`, and `entrypoint.sh`.
- **Non-root execution:** Runs as dedicated system user `appuser`.
- **Startup & Migrations:** `entrypoint.sh` executes `alembic upgrade head` before starting `uvicorn` on `0.0.0.0:${PORT:-8000}` (compatible with both Compose port `8000` and Render's `PORT=10000`).
- **Health check:** Probes `http://127.0.0.1:8000/health` every 15s.

### Frontend ([frontend/Dockerfile](file:///d:/Documents/Pradnya_Projects/CloudPulse/frontend/Dockerfile))
- **Multi-stage build:** Stage 1 (`node:22-alpine`) copies `package.json` + `package-lock.json`, runs reproducible `npm ci`, and compiles the static SPA bundle with `VITE_API_BASE_URL` build arg; Stage 2 (`nginxinc/nginx-unprivileged:1.27-alpine`) serves static assets cleanly with SPA fallback routing ([frontend/nginx.conf](file:///d:/Documents/Pradnya_Projects/CloudPulse/frontend/nginx.conf)).
- **Non-root execution:** Runs as unprivileged user UID `101` on port `8080`.
- **Health check:** Probes `http://127.0.0.1:8080/` via `wget`.

### Compose & Ignore Hygiene
- [backend/.dockerignore](file:///d:/Documents/Pradnya_Projects/CloudPulse/backend/.dockerignore) and [frontend/.dockerignore](file:///d:/Documents/Pradnya_Projects/CloudPulse/frontend/.dockerignore) prevent `.env*`, `.venv/`, `node_modules/`, caches, and `.git/` from entering image layers.
- Prometheus (`127.0.0.1:9090`) and Grafana (`127.0.0.1:3000`) bind exclusively to localhost in [docker-compose.yml](file:///d:/Documents/Pradnya_Projects/CloudPulse/docker-compose.yml).

---

## 3. Terraform Architecture (`terraform/`)

Terraform configures the managed production footprint without hardcoding any credentials:
- **`kislerdm/neon` (`~> 0.18.0`):** Provisions `neon_project.cloudpulse` with PostgreSQL 16, `0.25–0.5 CU` autoscaling, 5-minute compute auto-suspend, and `main` branch (`cloudpulse` database/role).
- **`render-oss/render` (`~> 1.0`):** Provisions `render_web_service.backend` (`plan = "free"`) building `./backend/Dockerfile`, running health checks on `/health/ready`, and injecting Neon's `DATABASE_URL` (`postgresql+psycopg://...`) plus JWT/admin/CORS settings.
- **`vercel/vercel` (`~> 2.0`):** Provisions `vercel_project.frontend` (Vite framework, `frontend/` root) and sets `VITE_API_BASE_URL` (`vercel_project_environment_variable.api_base_url`) to Render's backend URL.

See [terraform/README.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/terraform/README.md) for provider schema caveats (state credential storage, GitHub app authorization prerequisites, and `cors_origins` alignment).

---

## 4. Required GitHub Repository Secrets (for Future Automated CD / Terraform)

When enabling future automated deployment or remote Terraform runs from GitHub Actions, configure these encrypted Repository Secrets:

| Secret Name | Used By | Purpose |
|---|---|---|
| `NEON_API_KEY` | Terraform | Neon API authentication |
| `RENDER_API_KEY` | Terraform / Render API | Render service provisioning |
| `TF_VAR_render_owner_id` | Terraform | Render account/workspace owner ID |
| `VERCEL_API_TOKEN` | Terraform / Vercel CLI | Vercel project provisioning/deploy |
| `TF_VAR_jwt_secret_key` | Terraform -> Render | 32+ char backend JWT signing secret |
| `TF_VAR_admin_password_hash` | Terraform -> Render | Bcrypt password hash for admin login |
| `TF_VAR_metrics_auth_token` | Terraform -> Render | Optional bearer guard for `GET /metrics` |
| `RENDER_DEPLOY_HOOK_URL` | Optional CD | Trigger Render deploy after CI passes |

---

## 5. Deployment Architecture

```text
GitHub Repository
  ├── GitHub Actions CI (backend, agent, frontend, docker, terraform)
  │
  ├── Render Web Service (Docker: backend/Dockerfile)
  │     ├── Alembic auto-migrations -> Neon Serverless PostgreSQL (TLS)
  │     └── FastAPI REST API + /metrics
  │
  └── Vercel SPA Hosting (frontend/, Vite build)
        └── HTTPS REST requests -> Render Backend

Windows Laptop / Linux Servers
  └── Python Monitoring Agent (agent/main.py)
        └── Outbound HTTPS POST /api/v1/metrics/ingest -> Render Backend
```

---

## 6. Local Development vs. Production Configuration

| Setting | Local Development | Production (Neon + Render + Vercel) |
|---|---|---|
| **Database** | `postgres:16-alpine` in Docker Compose (`cloudpulse_pgdata`) | Neon Serverless PostgreSQL (`sslmode=require`) |
| **Backend URL** | `http://localhost:8000` (port `8000`) | `https://<service>.onrender.com` (`PORT=10000`) |
| **Frontend URL** | `http://localhost:5173` (Vite dev server) | `https://<project>.vercel.app` |
| **Agent Target** | `CLOUDPULSE_API_URL=http://localhost:8000` | `CLOUDPULSE_API_URL=https://<service>.onrender.com` |
| **CORS Origins** | `["http://localhost:5173"]` | `["https://<project>.vercel.app"]` |
| **Observability** | Prometheus (`127.0.0.1:9090`) + Grafana (`127.0.0.1:3000`) | Local Compose or external scraper using `METRICS_AUTH_TOKEN` |
| **Swagger Docs** | Enabled (`/docs`) when `ENVIRONMENT=development` | Disabled (`docs_url=None`) when `ENVIRONMENT=production` |

---

## 7. Deployment Steps & Limitations

### Pre-Deployment Steps (When Approved)
1. Push repository to GitHub and verify all 5 CI workflows pass green.
2. Connect the GitHub repo in Neon/Render/Vercel dashboards (granting Render & Vercel GitHub App access).
3. Set `NEON_API_KEY`, `RENDER_API_KEY`, `VERCEL_API_TOKEN`, and `TF_VAR_*` secrets, copy `terraform/terraform.tfvars.example` -> `terraform/terraform.tfvars`, and run `terraform init` + `terraform plan` to review changes before any `terraform apply`.
4. Update your Windows laptop `agent/.env` with `CLOUDPULSE_API_URL=https://<render-url>` and a newly registered machine's `cp_agt_...` token.

### Known Free-Tier Limitations
- **Render Free Plan:** Spins down after 15 minutes of inactivity (~30–50s cold start; agent exponential backoff handles this automatically); 750 free instance hours/month.
- **Neon Free Tier:** 0.5 GB storage limit and 5-minute inactivity compute auto-suspend; `METRICS_RETENTION_DAYS=30` should be paired with periodic pruning for long-term runs.
- **Vercel Hobby Plan:** Non-commercial usage, 100 GB bandwidth/month.
- **Grafana/Prometheus:** Managed free tiers on Render/Vercel do not bundle sidecar Prometheus/Grafana containers; keep local Compose for observability or connect an external scraper.
