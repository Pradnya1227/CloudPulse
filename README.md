# CloudPulse

**Centralized Infrastructure Monitoring & Alerting Platform**

CloudPulse is a full-stack infrastructure observability and alerting platform built for DevOps engineers and IT administrators to collect real system telemetry from Windows and Linux hosts, track host availability, evaluate stateful threshold alerts, and inspect historical performance from a single web dashboard.

---

## 1. Problem Statement

Engineering teams manage heterogeneous machines—developer laptops, on-premise Linux servers, and cloud virtual machines—where unmonitored CPU, memory, or disk saturation leads to silent performance degradation or downtime. Many monitored hosts sit behind home routers, NATs, or strict inbound firewalls where external scraping cannot reach them.

CloudPulse solves this with an **outbound push telemetry model**: a lightweight Python agent (`psutil` + `httpx`) executes directly on Windows or Linux hosts, requiring **zero inbound ports**, and streams real system metrics over HTTPS/HTTP to a centralized FastAPI backend backed by PostgreSQL.

---

## 2. Key Features

- **Cross-Platform Telemetry Agent (`agent/`):** Collects real CPU %, RAM (%, total/used/available bytes), Disk (%, total/used/available bytes), cumulative network bytes sent/received, hostname, OS metadata, and persistent OS machine identifiers (`MachineGuid` / `/etc/machine-id`) via `psutil` every 10 seconds (configurable), with exponential backoff retries and graceful `Ctrl+C` shutdown.
- **Dual-Plane Authentication:**
  - **Admin Plane:** Single-admin login (`POST /api/v1/auth/login`) backed by `bcrypt` password verification and HS256 JWT access tokens (`GET /api/v1/auth/me`). Dashboard access is private by default (`PUBLIC_READ_ONLY_DASHBOARD=false`).
  - **Agent Plane:** One-time `cp_agt_...` tokens issued on registration (`POST /api/v1/machines/register`); only SHA-256 hashes are stored in PostgreSQL, with token rotation, revocation (`is_active=false`), and strict machine ownership checks during ingestion.
- **Deterministic Availability Tracking:** Derives `online`, `offline`, and `never_reported` states from UTC timestamps against a configurable global timeout (`45s` default) or per-machine overrides.
- **Stateful Threshold Alert Engine:** Evaluates CPU (`75%/90%`), RAM (`80%/90%`), and Disk (`85%/95%`) on every metric ingestion inside a single database transaction—supporting machine-specific overrides, partial-unique-index deduplication, warning-to-critical escalation, automatic `system_recovery` resolution, and admin acknowledge/resolve workflows.
- **Historical Analytics (`15m`, `1h`, `24h`, `7d`):** Returns bounded raw series for short windows and SQL time-bucketed averages (`bucket_5m`, `bucket_1h`) with window-wide average and peak statistics.
- **Dark-Theme Operations Dashboard (`frontend/`):** React + TypeScript + Tailwind CSS + Recharts interface featuring Fleet Overview, Machines directory & registration modal, Machine Details charts, Alerts management, and Thresholds settings.
- **Platform Observability (`monitoring/`):** FastAPI exposes `/metrics` (`prometheus-client`) scraped by Prometheus and visualized in a pre-provisioned Grafana dashboard.
- **CI/CD & IaC (`.github/workflows/`, `terraform/`):** Modular GitHub Actions workflows for Backend, Agent, Frontend, Docker, and Terraform checks, plus declarative Terraform configurations targeting Neon, Render, and Vercel.

---

## 3. Architecture

```mermaid
flowchart TB
    subgraph Hosts["Monitored Hosts (Outbound Only — No Inbound Ports)"]
        WIN["Windows / Linux Host\nPython Agent (psutil + httpx)"]
    end

    subgraph App["Core CloudPulse Platform"]
        API["FastAPI Backend\nAuth · Machines · Ingestion · Alerts · Analytics\n+ Prometheus /metrics"]
        DB[("PostgreSQL 16\nDocker (Local) / Neon (Cloud)\nSQLAlchemy 2.0 + Alembic")]
        UI["React + Vite Dashboard\nTypeScript · Tailwind · Recharts\nLocal Vite / Vercel"]
    end

    subgraph Obs["Application Observability (Local Compose)"]
        PROM["Prometheus\nScrapes GET /metrics (15s)"]
        GRAF["Grafana\nProvisioned Overview Dashboard"]
    end

    subgraph Delivery["Automation & Provisioning"]
        GHA["GitHub Actions CI\nBackend · Agent · Frontend · Docker · Terraform"]
        TF["Terraform (terraform/)\nNeon · Render · Vercel IaC"]
    end

    WIN -->|"POST /api/v1/metrics/ingest\nBearer cp_agt_ token"| API
    API -->|"Transactional Read/Write"| DB
    UI -->|"HTTPS/HTTP REST + Admin JWT"| API
    PROM -->|"Scrape /metrics"| API
    GRAF -->|"PromQL"| PROM
    GHA -.->|"Automated Lint, Test & Build"| App
    TF -.->|"Declarative Cloud Resources"| App
```

- **Telemetry Collection (`agent/`):** Samples real OS stats with `psutil` and pushes payloads outward.
- **Ingestion & Processing (`backend/`):** Validates payloads with Pydantic v2, verifies agent ownership, updates `last_seen_at`, stores `metrics`, evaluates `alert_thresholds`/`alerts` atomically, and updates Prometheus counters/gauges.
- **Storage (`PostgreSQL`):** Managed schema via Alembic (`0001_initial_schema`, `0002_add_machine_description`).
- **Visualization (`frontend/`):** Polls live backend APIs when the browser tab is visible and renders Recharts time-series graphs.
- **Observability (`monitoring/`):** Tracks API throughput, latency quantiles, HTTP error rates, ingestion rate, DB connectivity, machine states, and open alerts.

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, Vite 6, TypeScript, Tailwind CSS, Recharts, React Router, Axios, Vitest |
| **Backend** | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PyJWT, `bcrypt`, `prometheus-client`, `pytest`, Ruff |
| **Monitoring Agent** | Python 3.11+, `psutil`, `httpx`, `python-dotenv`, `pytest`, Ruff |
| **Database** | PostgreSQL 16 (`psycopg` v3), Neon Serverless PostgreSQL (production target) |
| **Observability** | Prometheus (`prom/prometheus`), Grafana (`grafana/grafana`) |
| **DevOps & IaC** | Docker, Docker Compose, GitHub Actions, Terraform (`kislerdm/neon`, `render-oss/render`, `vercel/vercel`) |

---

## 5. Repository Structure

```text
CloudPulse/
├── .github/workflows/          # Backend, Agent, Frontend, Docker, and Terraform CI workflows
├── agent/                      # Standalone cross-platform psutil monitoring agent
│   ├── cloudpulse_agent/       # Config, logger (token redaction), psutil collector, httpx client
│   ├── tests/                  # Mocked unit tests
│   ├── main.py                 # Agent CLI entrypoint
│   └── .env.example
├── backend/                    # FastAPI REST API + Alert Engine + Alembic migrations
│   ├── alembic/                # Database migrations (0001, 0002)
│   ├── app/                    # Core config/security/metrics, DB, ORM models, schemas, services, routers
│   ├── tests/                  # Pytest suite (auth, machines, ingest, alerts, history, observability)
│   ├── Dockerfile              # Multi-stage non-root backend container
│   └── .env.example
├── frontend/                   # React + Vite + TypeScript SaaS dashboard
│   ├── src/                    # API client, AuthContext, polling hook, components, pages, Vitest tests
│   ├── Dockerfile              # Multi-stage Node build + unprivileged Nginx runtime
│   └── .env.example
├── monitoring/                 # Prometheus scrape config & Grafana datasource/dashboard provisioning
├── terraform/                  # Neon, Render, and Vercel IaC (variables, outputs, lockfile, README)
├── docker-compose.yml          # Local PostgreSQL, Backend, Prometheus, and Grafana stack
├── API_CONTRACT.md             # REST endpoint specifications
├── ARCHITECTURE.md             # System architecture & lifecycle flows
├── DATABASE_SCHEMA.md          # PostgreSQL ER diagram, constraints & indexes
├── DEVELOPMENT_ROADMAP.md      # Phased build & verification plan
├── DEVOPS.md                   # CI/CD, Docker, and deployment documentation
└── PROJECT_PLAN.md             # Scope, stack, and design specification
```

---

## 6. Screenshots

*Screenshots are not yet captured in the repository. Add screenshots after running the local stack:*

- **Fleet Overview (`/`):** `<!-- Placeholder: docs/screenshots/overview.png -->`
- **Machine Details & Historical Charts (`/machines/:id`):** `<!-- Placeholder: docs/screenshots/machine-detail.png -->`
- **Alerts & Thresholds (`/alerts`, `/settings`):** `<!-- Placeholder: docs/screenshots/alerts-thresholds.png -->`
- **Grafana Observability Dashboard (`http://127.0.0.1:3000`):** `<!-- Placeholder: docs/screenshots/grafana-overview.png -->`

---

## 7. Local Setup & Environment Configuration

### Prerequisites
- Docker Desktop (with Compose v2)
- Python `3.11+` (`3.13` tested)
- Node.js `20+` (`22` / `24` tested)
- Terraform `1.6+` (optional, for IaC validation/planning)

### 7.1 Configure Root & Component `.env` Files

Never commit `.env` files. Copy the templates and replace placeholders with generated random values:

```powershell
# 1. Root .env for Docker Compose
Copy-Item .env.example .env

# Generate a JWT secret (32+ bytes hex)
python -c "import secrets; print(secrets.token_hex(32))"

# Generate an admin bcrypt hash (escape '$' as '$$' inside root .env for Docker Compose)
python -c "import bcrypt; print(bcrypt.hashpw(b'YourStrongAdminPassword', bcrypt.gensalt()).decode())"

# 2. Frontend .env
Copy-Item frontend\.env.example frontend\.env
```

Key environment variables:
- **Root `.env`:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `PUBLIC_READ_ONLY_DASHBOARD=false`, `DEFAULT_HEARTBEAT_TIMEOUT_SECONDS=45`, `CORS_ORIGINS=["http://localhost:5173"]`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`.
- **Frontend `frontend/.env`:** `VITE_API_BASE_URL=http://localhost:8000`, `VITE_POLL_INTERVAL_MS=15000`.

### 7.2 Start Infrastructure with Docker Compose

```powershell
docker compose up -d --build
```

This starts PostgreSQL (`5432`), runs Alembic migrations (`0001` & `0002`) automatically inside `cloudpulse-backend` (`8000`), and starts Prometheus (`127.0.0.1:9090`) and Grafana (`127.0.0.1:3000`).

### 7.3 Start the Frontend Dashboard

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` and sign in using your configured `ADMIN_USERNAME` and password.

---

## 8. Monitoring Setup (Prometheus & Grafana)

- **Prometheus UI:** `http://127.0.0.1:9090` — verify `cloudpulse-backend` is `UP` under **Status -> Targets**.
- **Grafana UI:** `http://127.0.0.1:3000` — sign in with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` and open **Dashboards -> CloudPulse -> CloudPulse Backend & Infrastructure Observability**.
- Both services bind strictly to `127.0.0.1` so monitoring endpoints are not exposed publicly. See [monitoring/README.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/monitoring/README.md) for details.

---

## 9. Agent Registration & Execution (Windows / Linux)

1. In the dashboard, go to **Machines -> Register Machine**, enter your hostname (and optional display name/OS), and copy the generated `cp_agt_...` token (displayed **once**).
2. Configure the standalone agent in `agent/`:

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `agent/.env`:

```env
CLOUDPULSE_API_URL=http://localhost:8000
CLOUDPULSE_AGENT_TOKEN=cp_agt_<your_one_time_token>
CLOUDPULSE_MACHINE_ID=<registered_machine_uuid>
COLLECTION_INTERVAL_SECONDS=10
```

3. Run the agent:

```powershell
python main.py
```

Press `Ctrl+C` for graceful shutdown. On Linux hosts, follow the same workflow using `python3 -m venv .venv` and `source .venv/bin/activate` (see [agent/README.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/agent/README.md)).

---

## 10. Running Tests & Verification Checks

```powershell
# Backend lint & tests
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests alembic
.\.venv\Scripts\python.exe -m pytest tests -v

# Agent lint & unit tests
cd ..\agent
.\.venv\Scripts\python.exe -m ruff check cloudpulse_agent main.py tests
.\.venv\Scripts\python.exe -m pytest tests -v

# Frontend typecheck, lint, tests & production build
cd ..\frontend
npm run typecheck
npm run lint
npm test
npm run build

# Terraform & Docker checks
cd ..\terraform
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

---

## 11. Terraform & CI/CD Overview

- **GitHub Actions (`.github/workflows/`):** Automated CI workflows validate Backend, Agent, Frontend, Docker Compose/image builds (`push: false`), and Terraform formatting/validation.
- **Terraform (`terraform/`):** Targets **Neon** (`kislerdm/neon`), **Render** (`render-oss/render`), and **Vercel** (`vercel/vercel`) on free-tier defaults using environment-injected API keys and `TF_VAR_*` secrets. See [DEVOPS.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/DEVOPS.md) and [terraform/README.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/terraform/README.md).

---

## 12. Security Considerations

- **No Hardcoded Secrets:** All DB credentials, JWT keys, admin bcrypt hashes, and agent tokens are injected via environment variables and excluded via `.gitignore` / `.dockerignore`.
- **Agent Token Protection:** Raw tokens (`cp_agt_...`) are shown only at registration/rotation, stored solely as SHA-256 hashes in PostgreSQL, and redacted from agent logs via `TokenRedactingFilter`.
- **Strict Authorization & Ownership:** Dashboard reads and writes require Admin JWT by default (`PUBLIC_READ_ONLY_DASHBOARD=false`); metric ingestion validates token active status, `machine_id`, and `machine_identifier` ownership.
- **Container & Network Hardening:** Both Dockerfiles run as non-root users; FastAPI disables `/docs` when `ENVIRONMENT=production` and enforces configured `CORS_ORIGINS`; Prometheus and Grafana bind only to `127.0.0.1`.

---

## 13. Future Improvements

1. Implement backend `GET /api/v1/metrics/summary` and `GET /api/v1/machines/{machine_id}/metrics/current` endpoints (documented in [API_CONTRACT.md](file:///d:/Documents/Pradnya_Projects/CloudPulse/API_CONTRACT.md)) so the Overview page fetches fleet aggregates in a single query.
2. Add scheduled raw metrics retention pruning (enforcing `METRICS_RETENTION_DAYS`) and/or hourly rollups to keep Neon storage compact over multi-month runs.
3. Add notification delivery channels (email, Slack, or webhook dispatchers) when alerts trigger or escalate.
4. Support `HttpOnly` refresh/access cookies or multi-user RBAC for team deployments.
5. Package the Python monitoring agent as a native Windows Service / Linux `systemd` unit installer.
