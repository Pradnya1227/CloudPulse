# CloudPulse – Project Plan

## 1. Executive Summary

**CloudPulse** is a centralized infrastructure monitoring and alerting platform designed for DevOps engineers and IT administrators to track the health, availability, and resource utilization of distributed computers, servers, and virtual machines from a single web dashboard.

Unlike static mock dashboards, CloudPulse is built as an end-to-end operational system:
- A lightweight **Python Monitoring Agent** runs natively on Windows (starting with the developer's personal Windows laptop) and Linux hosts, collecting real system telemetry via `psutil`.
- Agents transmit telemetry over **outbound HTTPS** to a centrally hosted **FastAPI Backend**, requiring zero inbound ports or firewall openings on monitored machines.
- Telemetry, machine metadata, threshold rules, and alert lifecycles are persisted in **PostgreSQL** (hosted on **Neon**).
- A **React + TypeScript + Tailwind CSS + Recharts** dashboard (hosted on **Vercel**) visualizes live fleet health, machine availability states, historical analytics, and alert workflows.
- Backend operational metrics are exposed for **Prometheus** and visualized in **Grafana**.

---

## 2. Real-World Purpose & Operational Model

Organizations run workloads across heterogeneous machines (developer workstations, on-premise Linux servers, cloud VMs). When CPU, RAM, or disk capacity saturates, applications degrade or fail silently.

CloudPulse addresses this by providing:
1. **Real-Time Telemetry Collection:** Accurate OS-level CPU, memory, disk, and network I/O measurements.
2. **Push-Based Outbound Architecture:** Agents initiate outbound HTTPS connections to the central API, functioning reliably behind home routers, corporate NATs, and dynamic IPs—no cloud VM is required to begin monitoring.
3. **Availability & Heartbeat Tracking:** Distinguishes `online`, `offline`, and `never_reported` machines using a configurable heartbeat timeout.
4. **Stateful Threshold Alerting:** Triggers alerts when CPU, RAM, or disk exceeds configured thresholds, suppresses duplicate alerts while the condition persists, supports user acknowledgment/resolution, and automatically resolves alerts upon metric recovery.
5. **Historical Trend Analysis:** Persists time-series records in PostgreSQL for 15-minute, 1-hour, 24-hour, and 7-day queries.

---

## 3. Approved Technology Stack

| Layer | Technologies | Notes |
|---|---|---|
| **Frontend** | React, Vite, TypeScript, Tailwind CSS, Recharts | Hosted on Vercel |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic | Hosted on Render |
| **Database** | PostgreSQL (local Docker for dev, Neon for production) | Managed serverless Postgres |
| **Monitoring Agent** | Python 3.11+, `psutil`, `httpx` | Cross-platform (Windows & Linux) |
| **Observability** | Prometheus (`prometheus-client`), Grafana | Backend & ingestion observability |
| **Containerization & CI/CD** | Docker, Docker Compose, GitHub Actions | Multi-stage backend image, automated checks |
| **Infrastructure as Code** | Terraform | Separate vars/secrets, plan-before-apply |

### Note on Agent HTTP Client (`httpx` vs `requests`)
We select **`httpx`** for the monitoring agent because it offers a clean synchronous API (or async if extended later), strict timeout configuration, HTTP/2 support, and aligns cleanly with modern Python/FastAPI tooling.

### Evaluation of Ansible
**Decision: Do not include Ansible in the initial stack.**
- **Justification:** CloudPulse's backend, frontend, and database run on managed PaaS/SaaS providers (Render, Vercel, Neon) where the host OS is abstracted away and managed via platform APIs/Terraform and GitHub Actions. The only self-managed host initially is a single personal Windows laptop, where a local Python virtual environment (or optional Windows Task Scheduler / service wrapper) is simpler and more idiomatic than Ansible (which primarily targets SSH-managed Linux fleets and requires WinRM setup on Windows).
- **Future Trigger:** If CloudPulse is later deployed across dozens of self-managed Linux VMs requiring automated agent installation and `systemd` service provisioning, an `infrastructure/ansible/` playbook can be added cleanly without altering the agent or backend.

---

## 4. Planned Repository Structure

```text
CloudPulse/
├── .github/
│   └── workflows/
│       ├── ci.yml                  # Lint, typecheck, backend pytest, frontend build, terraform validate
│       └── cd.yml                  # Deployment triggers / hooks for Render & Vercel
├── agent/
│   ├── cloudpulse_agent/
│   │   ├── __init__.py
│   │   ├── main.py                 # CLI entrypoint, collection loop, graceful shutdown
│   │   ├── config.py               # Environment & CLI config loading
│   │   ├── collector.py            # psutil CPU, RAM, Disk, Network & host metadata collection
│   │   ├── client.py               # Outbound HTTPS client with retry/backoff
│   │   └── logger.py               # Structured logging with token redaction
│   ├── tests/
│   │   └── test_collector.py
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   └── env.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                 # FastAPI app factory, CORS, router registration, lifespan
│   │   ├── core/
│   │   │   ├── config.py           # Pydantic Settings (env vars)
│   │   │   ├── security.py         # Token generation, SHA-256 hashing, auth dependencies
│   │   │   └── metrics.py          # Prometheus counters, histograms, gauges
│   │   ├── db/
│   │   │   ├── base.py             # SQLAlchemy DeclarativeBase
│   │   │   └── session.py          # Engine & SessionLocal dependency
│   │   ├── models/                 # SQLAlchemy ORM models (machine, metric, alert, threshold)
│   │   ├── schemas/                # Pydantic request/response schemas
│   │   ├── services/               # Alert evaluator, availability calculator, analytics queries
│   │   └── api/
│   │       └── v1/
│   │           ├── health.py
│   │           ├── machines.py
│   │           ├── metrics.py
│   │           ├── alerts.py
│   │           └── thresholds.py
│   ├── tests/
│   ├── .env.example
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                    # Typed HTTP client & endpoint wrappers
│   │   ├── components/             # Layout, cards, status badges, charts, tables, modals
│   │   ├── pages/                  # Overview, Machines, MachineDetail, Alerts, Settings
│   │   ├── types/                  # TypeScript API & domain interfaces
│   │   ├── utils/                  # Formatters (bytes, relative time, percentages)
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── vite.config.ts
├── infrastructure/
│   └── terraform/
│       ├── main.tf
│       ├── variables.tf
│       ├── outputs.tf
│       ├── providers.tf
│       └── terraform.tfvars.example
├── monitoring/
│   ├── prometheus/
│   │   └── prometheus.yml
│   └── grafana/
│       ├── provisioning/
│       │   ├── datasources/
│       │   └── dashboards/
│       └── dashboards/
│           └── cloudpulse-backend.json
├── docker-compose.yml              # Local dev stack: Postgres, Backend, Prometheus, Grafana
├── .gitignore
├── PROJECT_PLAN.md
├── ARCHITECTURE.md
├── API_CONTRACT.md
├── DATABASE_SCHEMA.md
├── DEVELOPMENT_ROADMAP.md
└── README.md
```

---

## 5. UI Design Direction

- **Theme:** Dark navy canvas (`#0B1120` background, `#111827` / `#1E293B` elevated cards, `#1F2937` subtle borders).
- **Accents:** Electric blue (`#3B82F6`) for primary actions and CPU/network series; violet (`#8B5CF6`) for secondary highlights and memory/accent indicators; emerald (`#10B981`), amber (`#F59E0B`), and rose (`#EF4444`) strictly reserved for operational health states (`online`, `warning`, `offline`/`critical`).
- **Views:**
  1. **Overview Dashboard:** Fleet KPI strip (Total Machines, Online, Offline, Active Alerts), fleet utilization summary cards, resource overview charts, recent alerts feed, and quick machine status grid.
  2. **Machines Directory:** Searchable/filterable table showing hostname, OS, machine ID, status badge (`Online`, `Offline`, `Never Reported`), last seen timestamp, live CPU/RAM/Disk bars, and "Register Machine" modal (displaying the one-time agent token with copy instructions).
  3. **Machine Detail View:** Host metadata, individual KPI cards, Recharts time-series charts with time-range selector (`15m`, `1h`, `24h`, `7d`) and resource filters (`CPU`, `RAM`, `Disk`, `Network`), machine-specific alert history, and per-machine threshold overrides.
  4. **Alerts & Thresholds View:** Active/Acknowledged/Resolved alert tabs with acknowledge/resolve actions, plus global and per-machine threshold configuration form.

---

## 6. Deployment Constraints & Free-Tier Limitations

Understanding free-tier constraints upfront prevents surprises during deployment:

| Platform | Free-Tier Limitation | Impact on CloudPulse | Mitigation Strategy |
|---|---|---|---|
| **Render (Backend)** | Free Web Services spin down after **15 minutes of inactivity**; cold starts take ~30–50 seconds; **750 free instance hours/month**; ephemeral local filesystem. | If no agent sends metrics for >15 min (e.g., laptop asleep), the first request after waking hits a cold start. Also, a 10-second agent heartbeat keeps Render awake while the laptop is on, consuming ~24h/day (720h/mo fits within 750h for a single service, but tight if running multiple services). | 1. Agent retry/backoff tolerates 30–60s cold-start timeouts gracefully.<br>2. All state is in Neon Postgres (zero reliance on Render local disk).<br>3. Optional configurable interval (e.g., 10s default locally, or 30–60s if preserving compute). |
| **Neon (PostgreSQL)** | Free tier provides **0.5 GB storage**, **100 CU-hours/month** (or project compute limits), and **auto-suspends** after 5 minutes of inactivity. | Continuous 10s ingestion keeps Neon compute active while the laptop is running. At ~60,480 rows/week for 1 machine, 0.5 GB holds several months of raw metrics. | 1. Keep metric rows compact and properly indexed.<br>2. Implement a configurable data-retention pruning policy (e.g., purge raw metrics older than 30 days).<br>3. Handle brief DB wakeup latency cleanly in SQLAlchemy connection pooling (`pool_pre_ping=True`). |
| **Vercel (Frontend)** | Hobby plan: 100 GB bandwidth/month, static/SPA hosting, no commercial SLA. | Negligible impact for React SPA; polling interval (e.g., 10–15s when tab is active) stays well within limits. | Pause or throttle frontend polling when browser tab is hidden (`document.visibilityState`). |
| **Prometheus & Grafana** | Render free tier does not run background Prometheus/Grafana containers alongside the backend without separate hosting. | Local Docker Compose runs Prometheus + Grafana cleanly. In production, a remote scraper (or Grafana Cloud free tier) is needed, and scraping a free Render backend every 15s prevents it from sleeping. | Run full Prometheus + Grafana locally via `docker-compose.yml` during dev/demo, and document optional Grafana Cloud / external Prometheus scrape configuration with bearer/basic protection or internal exposure. |
| **Windows Laptop Only** | Laptop sleeps, hibernates, or switches Wi-Fi networks. | Expected gaps in historical charts; machine transitions to `offline` after `heartbeat_timeout_seconds` elapses. | Agent logs outage, retries with capped exponential backoff, and resumes seamlessly when connectivity returns. |

---

## 7. Security Considerations Summary

1. **Dual-Plane Authentication:**
   - **Agent Plane:** Each registered machine receives a unique, high-entropy random API token (`cp_agt_<random>`). The backend stores only its cryptographic hash (`SHA-256`) and a short non-secret prefix for display.
   - **Admin/Dashboard Plane:** Mutating dashboard actions (machine registration, token rotation, deletion, threshold updates, alert acknowledgment/resolution) require an admin credential (`ADMIN_API_KEY` / signed JWT session—see Decisions Requiring Approval).
2. **Zero Hardcoded Secrets:** All DB URLs, admin credentials, CORS origins, and agent tokens live in `.env` files (gitignored) and platform secret managers (Render, Vercel, GitHub Secrets). `.env.example` templates are committed for every component.
3. **Strict Input Validation:** Pydantic models enforce numeric bounds (e.g., `0.0 <= percent <= 100.0`, non-negative byte counts, valid timestamps/identifiers).
4. **Log Hygiene:** Agent and backend loggers explicitly mask or omit `Authorization` headers and tokens.
5. **CORS & Credential Isolation:** FastAPI CORS allows only configured frontend origins (`CORS_ORIGINS`). Database credentials never leave the backend environment.

---

## 8. Decisions Requiring User Approval

Before beginning **Phase 1 (Backend & Database Foundation)**, please review and approve:
1. **Dashboard Admin Authentication Scope:** Should the dashboard include a login screen backed by a single admin account (username/password hashed in env vars issuing a short-lived JWT) to protect mutating endpoints, while allowing either authenticated-only or read-only portfolio viewing? *(Recommended: JWT login for mutating actions + optional `PUBLIC_READ_ONLY_DASHBOARD=true` toggle for portfolio demo visitors.)*
2. **Default Heartbeat Timeout:** Proposed default `HEARTBEAT_TIMEOUT_SECONDS = 45` (4.5x the 10-second agent interval, tolerating 3 missed heartbeats before marking a machine `offline`).
3. **Default Global Alert Thresholds:** Proposed defaults seeded via configuration/migration:
   - CPU: Warning `75%`, Critical `90%`
   - RAM: Warning `80%`, Critical `90%`
   - Disk: Warning `85%`, Critical `95%`
4. **Terraform Provider Scope:** Since Render/Vercel/Neon Terraform providers require API tokens for live state management, confirm whether Terraform should target **provider-backed resources for Render + Neon + Vercel** (validated offline via `terraform validate`, applied only with explicit approval) rather than AWS/GCP VMs.
