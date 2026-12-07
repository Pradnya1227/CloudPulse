# CloudPulse – Development Roadmap

This project is built incrementally in verified phases. Each phase produces working, tested functionality before moving to the next.

---

## Phase 0: Project Planning & Architecture Sign-Off *(Current Phase)*
- **Objectives:** Establish system architecture, folder structure, PostgreSQL schema, API contract, security boundaries, and deployment constraints.
- **Deliverables:**
  - `PROJECT_PLAN.md`
  - `ARCHITECTURE.md`
  - `DATABASE_SCHEMA.md`
  - `API_CONTRACT.md`
  - `DEVELOPMENT_ROADMAP.md`
- **Exit Gate:** User reviews and approves the architecture, authentication model, default thresholds, and Terraform scope.

---

## Phase 1: Repository Setup, Local Environment & Database Foundation
- **Objectives:** Initialize repository hygiene, local Docker Compose infrastructure, FastAPI skeleton, SQLAlchemy 2.0 models, and Alembic migrations.
- **Deliverables:**
  - Root `.gitignore` (ensuring `.env` files, `node_modules`, `.venv`, `__pycache__`, `.terraform/` are never committed).
  - `docker-compose.yml` (PostgreSQL 16 with persistent named volume and healthcheck, Backend service).
  - `backend/` project skeleton, `pyproject.toml`, `requirements.txt`, `.env.example`.
  - SQLAlchemy models (`machines`, `metrics`, `alert_thresholds`, `alerts`) and initial Alembic migration (including default global thresholds).
  - `GET /health` and `GET /health/ready` endpoints.
- **Verification Gate:** `docker compose up` starts Postgres + FastAPI cleanly, Alembic applies migrations with zero errors, and `/health/ready` returns `200 OK` with `"database": "connected"`.

---

## Phase 2: Backend Core APIs, Agent Auth & Alert Engine
- **Objectives:** Implement secure machine registration, agent token authentication, telemetry ingestion, availability evaluation, alert deduplication/recovery, and historical analytics queries.
- **Deliverables:**
  - Admin authentication (`POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `AdminAuth` dependency).
  - Machine CRUD & token rotation endpoints (`/api/v1/machines/*`).
  - Telemetry ingestion endpoint (`POST /api/v1/metrics/ingest`) with `AgentAuth`, Pydantic bounds validation, and `machine_identifier` consistency enforcement.
  - Alert evaluation service (warning/critical triggering, severity escalation, deduplication, `system_recovery` auto-resolution).
  - Alert & threshold endpoints (`/api/v1/alerts/*`, `/api/v1/thresholds`).
  - Fleet summary & historical analytics endpoints (`15m`, `1h`, `24h`, `7d` with `date_trunc` aggregation).
  - Comprehensive `pytest` unit and integration test suite.
- **Verification Gate:** All `pytest` suites pass against Postgres; duplicate alerts are blocked; recovery resolves open alerts; `online`/`offline`/`never_reported` states transition accurately.

---

## Phase 3: Python Monitoring Agent (Windows & Linux)
- **Objectives:** Build the standalone `psutil` monitoring agent and verify live telemetry streaming from the Windows laptop to the local FastAPI backend.
- **Deliverables:**
  - `agent/` package with `collector.py`, `client.py`, `config.py`, `logger.py`, `main.py`, and `.env.example`.
  - Real `psutil` collection (CPU %, RAM %, total/used/available bytes, Disk %, total/used/available bytes, network bytes sent/recv, hostname, OS, persistent OS machine identifier, UTC timestamp).
  - Outbound `httpx` client with configurable URL/interval (10s default), Bearer token auth, exponential backoff retry on network outages/5xx, and token-redacted logging.
  - Graceful shutdown (`SIGINT`/`SIGTERM`).
  - Agent unit tests (`pytest` with mocked network transport, real `psutil` sanity checks).
- **Verification Gate:** Running the agent on the Windows laptop populates real metrics in PostgreSQL every 10 seconds, survives temporary backend restarts without crashing, and transitions the machine from `never_reported` -> `online` -> `offline` (when stopped for >45s).

---

## Phase 4: Centralized React Dashboard
- **Objectives:** Build the dark-navy SaaS frontend in React + Vite + TypeScript + Tailwind CSS + Recharts.
- **Deliverables:**
  - `frontend/` setup with Tailwind dark-navy palette and blue/violet accents.
  - Typed API client + React state/polling hooks (pausing when browser tab is hidden).
  - Admin login modal/page (and optional read-only demo mode support).
  - **Overview Page:** Fleet KPIs (Total, Online, Offline, Active Alerts), resource averages, recent alerts feed, machine status cards.
  - **Machines Page:** Status-badged machine table (`Online`, `Offline`, `Never Reported`) + Register Machine modal (one-time token display & copy snippet) + token rotation / delete.
  - **Machine Detail Page:** Real-time KPIs, Recharts historical charts (`15m`, `1h`, `24h`, `7d`), resource filters (`CPU`, `RAM`, `Disk`, `Network`), per-machine thresholds & alerts.
  - **Alerts & Thresholds Page:** Filterable alert table with Acknowledge/Resolve actions and threshold configuration UI.
  - Frontend typecheck (`tsc --noEmit`) and production build (`vite build`) checks.
- **Verification Gate:** Live Windows laptop metrics render smoothly in Recharts; registering a machine, viewing historical ranges, triggering/acknowledging/resolving a threshold alert all work end-to-end in the browser.

---

## Phase 5: Observability (Prometheus & Grafana)
- **Objectives:** Instrument the FastAPI backend for Prometheus scraping and provision Grafana dashboards.
- **Deliverables:**
  - `GET /metrics` endpoint using `prometheus-client` (HTTP metrics, ingestion counters, machine status gauges, active alert gauges).
  - `monitoring/prometheus/prometheus.yml` scrape configuration.
  - `monitoring/grafana/` datasource provisioning and `cloudpulse-backend.json` dashboard.
  - Integration into `docker-compose.yml` with healthchecks and persistent Grafana volume.
- **Verification Gate:** Prometheus target `cloudpulse-backend` reports `UP`, and Grafana displays live backend ingestion & latency charts.

---

## Phase 6: DevOps, CI/CD, Terraform & Cloud Deployment
- **Objectives:** Containerize for production, automate CI/CD via GitHub Actions, define Terraform IaC, and deploy to Neon + Render + Vercel.
- **Deliverables:**
  - Multi-stage, non-root optimized `backend/Dockerfile`.
  - `.github/workflows/ci.yml` (backend ruff/pytest, agent pytest, frontend lint/typecheck/build, `terraform fmt -check` & `terraform validate`).
  - `.github/workflows/cd.yml` (deployment hooks / release automation using GitHub Secrets).
  - `infrastructure/terraform/` (`providers.tf`, `variables.tf`, `main.tf`, `outputs.tf`, `terraform.tfvars.example`) targeting managed resources with zero hardcoded secrets.
  - Cloud deployment to **Neon** (Postgres), **Render** (FastAPI), and **Vercel** (React).
- **Verification Gate:** CI pipeline passes green on GitHub; `terraform validate` and `terraform plan` succeed; Windows laptop agent streams real telemetry over **outbound HTTPS** to the live Render URL and appears live on the Vercel dashboard.

---

## Phase 7: Final Verification & Portfolio Documentation
- **Objectives:** End-to-end verification, operational runbooks, and portfolio presentation.
- **Deliverables:**
  - Comprehensive `README.md` (architecture diagram, local quickstart, Windows agent setup guide, Linux agent compatibility notes, cloud deployment guide, troubleshooting).
  - Verified test & CI badge readiness.
- **Exit Gate:** Clean repository with zero committed secrets, full end-to-end Windows-to-Cloud live demo working reliably.
