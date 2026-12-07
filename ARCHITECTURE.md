# CloudPulse – System Architecture

## 1. Architectural Overview

CloudPulse follows a **centralized push-based telemetry architecture**. Monitored machines do not expose any listening ports or accept inbound connections. Instead, lightweight Python agents collect OS metrics locally and transmit them over outbound HTTPS to a stateless FastAPI backend backed by Neon PostgreSQL.

```mermaid
flowchart LR
    subgraph Hosts["Monitored Machines (No Inbound Ports)"]
        WIN["Windows Laptop\n(Python Agent + psutil)"]
        LNX["Future Linux / Cloud VMs\n(Python Agent + psutil)"]
    end

    subgraph Cloud["Hosted Platform"]
        API["FastAPI Backend\n(Render / Docker)"]
        DB[("PostgreSQL Database\n(Neon / Local Docker)")]
        UI["React + Vite Dashboard\n(Vercel)"]
    end

    subgraph Obs["Observability Stack"]
        PROM["Prometheus\n(/metrics scraper)"]
        GRAF["Grafana\n(Dashboards)"]
    end

    WIN -->|"Outbound HTTPS POST\nBearer Agent Token (10s)"| API
    LNX -.->|"Outbound HTTPS POST\nBearer Agent Token"| API
    API -->|"SQLAlchemy 2.0\nRead / Write"| DB
    UI -->|"HTTPS REST API\n(CORS + Admin Auth)"| API
    PROM -->|"Scrape GET /metrics"| API
    GRAF -->|"PromQL Queries"| PROM
```

---

## 2. Component Architecture

### 2.1 Python Monitoring Agent (`agent/`)
- **Runtime:** Python 3.11+ executing directly on Windows 10/11 (and compatible with Linux).
- **Telemetry Collection (`psutil`):**
  - **CPU:** `psutil.cpu_percent(interval=1)` (non-blocking warm-up or 1-second sampling window to prevent `0.0` initial artifacts).
  - **RAM:** `psutil.virtual_memory()` -> `percent`, `total`, `used`, `available`.
  - **Disk:** `psutil.disk_usage(mount)` -> on Windows defaults to system drive (`C:\` or `os.path.splitdrive(sys.executable)[0] + "\\"`), on Linux defaults to `/`; configurable via `AGENT_DISK_PATH`.
  - **Network:** `psutil.net_io_counters()` -> cumulative `bytes_sent` and `bytes_recv` (dashboard/API can display cumulative counters and compute transfer rates `bytes/sec` between consecutive samples).
  - **Host Identity:** `socket.gethostname()`, `platform.system()` / `platform.release()`, and a stable `machine_identifier` derived from OS machine GUID (Windows `MachineGuid` registry key or `/etc/machine-id` on Linux, falling back to a persisted local UUID file `.cloudpulse_machine_id` if unavailable).
- **Reliability & Resilience:**
  - **Default Interval:** `10` seconds (`AGENT_INTERVAL_SECONDS`).
  - **Retry Policy:** On connection errors, DNS failures, timeouts, or HTTP `5xx` responses (including Render free-tier cold starts), retries with exponential backoff + jitter (e.g., 2s -> 4s -> 8s -> max 60s) without crashing the main loop.
  - **Non-Retryable Errors:** Logs clear diagnostic messages on `401 Unauthorized` or `403 Forbidden` (invalid/disabled token) without tight-looping.
  - **Graceful Shutdown:** Registers `SIGINT` and `SIGTERM` handlers (plus Windows `CTRL_C_EVENT`) to finish an in-flight request cleanly and close the `httpx.Client` connection pool.

### 2.2 FastAPI Backend (`backend/`)
- **Framework:** FastAPI with Pydantic v2 validation and clean service-layer separation.
- **Responsibilities:**
  1. **Ingestion Endpoint:** Authenticates the agent token, validates telemetry ranges, updates the machine's `last_seen_at` and host metadata, persists the metric snapshot, runs synchronous alert evaluation/recovery, and updates Prometheus metrics.
  2. **Fleet & Availability Engine:** Computes machine availability dynamically at read time from `last_seen_at` vs `now(UTC)` and `heartbeat_timeout_seconds`.
  3. **Alert Engine:** Evaluates CPU, RAM, and Disk percentages against machine-specific overrides or global defaults, maintaining stateful deduplication and automatic recovery.
  4. **Historical Analytics Query Service:** Serves raw points for short windows (`15m`, `1h`) and time-bucketed aggregates (`date_trunc`) for longer windows (`24h`, `7d`) directly from PostgreSQL.
  5. **Prometheus Exporter:** Exposes `/metrics` with HTTP request latency/counts, total ingested metric batches, active alert gauges, and machine availability counts.

### 2.3 PostgreSQL Database (`Neon` / Local Docker)
- Stores `machines`, `metrics`, `alert_thresholds`, and `alerts`.
- Local development uses a containerized `postgres:16-alpine` instance with persistent Docker volume.
- Production uses **Neon Serverless PostgreSQL** over TLS (`sslmode=require`), managed via Alembic schema migrations.

### 2.4 React Frontend (`frontend/`)
- Built with React, Vite, TypeScript, Tailwind CSS, and Recharts.
- Communicates exclusively with the FastAPI backend over HTTPS using environment-configured `VITE_API_BASE_URL`.
- Never stores or accesses database credentials or agent tokens (except displaying a newly created agent token once immediately after registration).

### 2.5 Observability (`monitoring/`)
- **Prometheus** scrapes FastAPI's `/metrics` endpoint at a configurable interval (e.g., 15s locally).
- **Grafana** is pre-provisioned via YAML/JSON files in `monitoring/grafana/` with a Prometheus datasource and a CloudPulse Backend Observability dashboard (API request rate, P95 latency, ingestion throughput, error rate, active alerts).

---

## 3. Machine Registration & Authentication Flow

CloudPulse separates **Machine Registration** (an administrative action) from **Metrics Ingestion** (an automated agent action).

```mermaid
sequenceDiagram
    actor Admin as DevOps / Admin
    participant UI as React Dashboard
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant Agent as Windows Python Agent

    Admin->>UI: Click "Register Machine" (hostname, optional display_name)
    UI->>API: POST /api/v1/machines/register (Admin Auth)
    API->>API: Generate 32-byte token ("cp_agt_...")<br/>Compute SHA-256 hash
    API->>DB: INSERT machines (agent_token_hash, last_seen_at=NULL)
    DB-->>API: Machine record created
    API-->>UI: 201 Created { machine_id, agent_token (shown once) }
    UI-->>Admin: Display token + .env setup snippet

    Admin->>Agent: Configure AGENT_TOKEN & BACKEND_URL in agent/.env
    Agent->>API: POST /api/v1/metrics/ingest (Authorization: Bearer cp_agt_...)
    API->>API: Hash incoming token -> SHA-256
    API->>DB: Lookup machine by agent_token_hash WHERE is_active=true
    DB-->>API: Valid machine record
    API->>DB: UPDATE last_seen_at, INSERT metrics, evaluate alerts
    API-->>Agent: 202 Accepted / 201 Created
```

### Why Hash Agent Tokens with SHA-256?
- Agent tokens are high-entropy machine-generated secrets (`secrets.token_urlsafe(32)` -> 256 bits of entropy), **not** low-entropy human passwords.
- Hashing with `SHA-256` allows an indexed `O(1)` lookup in PostgreSQL on every 10-second ingestion request without incurring the 100–300ms CPU penalty of `bcrypt`/`argon2` on high-frequency telemetry writes.
- Plaintext tokens are **never stored** in the database and **never logged**. If a token is compromised or lost, the admin uses `/rotate-token` to invalidate the old hash and issue a new token.

---

## 4. Online / Offline / Never-Reported Detection

Machine availability is **derived deterministically from database timestamps** rather than relying on fragile background cron jobs that could drift or miss runs when Render spins down:

1. **Effective Timeout:**
   `timeout = machine.heartbeat_timeout_seconds or settings.DEFAULT_HEARTBEAT_TIMEOUT_SECONDS` (default: `45` seconds).
2. **State Evaluation (`now = datetime.now(timezone.utc)`):**
   - If `machine.last_seen_at is None`:
     -> Status is **`never_reported`** (machine is registered, awaiting first agent check-in).
   - Else if `(now - machine.last_seen_at).total_seconds() <= timeout`:
     -> Status is **`online`**.
   - Else (`(now - machine.last_seen_at).total_seconds() > timeout`):
     -> Status is **`offline`**.

**Advantages of read-time evaluation:**
- Zero race conditions or stale status flags if the backend restarts or sleeps on Render free tier.
- Always accurate to the second when the dashboard refreshes.
- Supports per-machine timeout overrides (e.g., 45s for a 10s laptop agent, 180s for a 60s batch server).

---

## 5. Alert Evaluation, Deduplication & Recovery Flow

Alert evaluation executes transactionally inside the metric ingestion service whenever a valid metric payload arrives:

```mermaid
flowchart TD
    M["Incoming Metric Snapshot\n(CPU, RAM, Disk %)"] --> T["Load Effective Thresholds\n(Machine Override > Global Default)"]
    T --> L{"For each enabled resource\n(cpu, ram, disk)"}
    L --> C{"value >= critical_threshold\nor value >= warning_threshold?"}
    C -- Yes --> E{"Existing active or\nacknowledged alert\nfor machine + resource?"}
    E -- No --> N["INSERT new Alert\n(status='active', severity, observed_value)"]
    E -- Yes --> U["Do NOT create duplicate;\noptionally escalate warning -> critical\nif severity increased"]
    C -- No --> R{"Existing active or\nacknowledged alert\nfor machine + resource?"}
    R -- Yes --> RES["UPDATE Alert\nstatus='resolved', resolved_at=now,\nresolved_by='system_recovery'"]
    R -- No --> OK["No action needed"]
```

- **Duplicate Prevention:** Enforced both in application logic and via a PostgreSQL partial unique index (`UNIQUE (machine_id, resource_type) WHERE status IN ('active', 'acknowledged')`). Even under concurrent requests, two active alerts cannot exist for the same `(machine, resource)`.
- **Severity Escalation:** If an alert is currently `warning` and usage crosses `critical_threshold`, the existing alert's `severity`, `observed_value`, and `threshold_value` are updated rather than spawning a second alert.
- **Recovery:** When usage drops strictly below the triggered threshold (specifically below `warning_threshold` if configured, otherwise `critical_threshold`), the alert transitions automatically to `resolved` with `resolved_by = 'system_recovery'`.

---

## 6. Historical Analytics & Query Design

PostgreSQL stores every valid metric sample with UTC timestamps (`TIMESTAMPTZ`).

| Time Range | Window | Query Strategy | Target Data Points |
|---|---|---|---|
| `15m` | Last 15 minutes | Raw rows (`~90` points at 10s interval) | ~90 |
| `1h` | Last 1 hour | Raw rows (`~360` points at 10s interval) | ~360 |
| `24h` | Last 24 hours | `date_trunc('minute', ...)` or 5-minute buckets (`AVG`, `MAX`) | ~288 |
| `7d` | Last 7 days | Hourly buckets (`date_trunc('hour', ...)`) (`AVG`, `MAX`) | ~168 |

Bucketing `24h` and `7d` queries inside PostgreSQL prevents sending 60,000+ JSON objects to the browser and keeps Recharts rendering smooth and responsive.

---

## 7. Security & Network Architecture

- **Windows Laptop Safety:** Zero inbound firewall rules, zero ngrok/tunneling exposure, zero UPnP. Only outbound HTTPS (`443`) from `cloudpulse-agent` to `https://<backend-domain>/api/v1/metrics/ingest`.
- **CORS:** FastAPI `CORSMiddleware` configured strictly from `CORS_ORIGINS` (e.g., `http://localhost:5173` locally, `https://<vercel-app>.vercel.app` in production).
- **Secret Management:**
  - `.env` files are excluded in `.gitignore`.
  - `.env.example` files document required variables with placeholder values.
  - GitHub Actions uses encrypted repository secrets.
  - Terraform separates `variables.tf` from `*.tfvars` (gitignored) and marks sensitive variables/outputs with `sensitive = true`.
