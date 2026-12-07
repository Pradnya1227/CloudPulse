# CloudPulse – API Contract

**Base Prefix:** `/api/v1` (except operational endpoints `/health`, `/health/ready`, `/metrics`)  
**Content-Type:** `application/json` (except `/metrics` which returns `text/plain; version=0.0.4`)  
**Timestamps:** ISO-8601 UTC strings (e.g., `2026-12-07T07:15:00Z`)

---

## 1. Authentication & Security Model

CloudPulse uses two distinct authentication planes:

1. **Agent Authentication (`AgentAuth`):**
   - Header: `Authorization: Bearer <agent_token>`
   - Used exclusively by the monitoring agent on `/api/v1/metrics/ingest`.
   - Backend hashes the incoming token using SHA-256 and matches `machines.agent_token_hash` where `is_active = true`.
2. **Admin / Operator Authentication (`AdminAuth`):**
   - Protects mutating dashboard endpoints (machine registration, token rotation, machine updates/deletion, threshold changes, alert acknowledgment/resolution).
   - Header: `Authorization: Bearer <admin_jwt>` (obtained via `POST /api/v1/auth/login`) or `X-Admin-API-Key` for programmatic automation.
   - Read endpoints (`GET /machines`, `GET /metrics/*`, `GET /alerts`, `GET /thresholds`) can be configured via `PUBLIC_READ_ONLY_DASHBOARD` (`true` for portfolio demo mode, `false` to require Admin JWT on all dashboard reads).

---

## 2. Standard Error Envelope

All `4xx` and `5xx` JSON responses use a consistent error format:

```json
{
  "detail": "Invalid or inactive agent token.",
  "error_code": "INVALID_AGENT_TOKEN",
  "timestamp": "2026-12-07T07:15:00Z"
}
```

---

## 3. Operational & Observability Endpoints

### `GET /health`
- **Auth:** None
- **Purpose:** Liveness probe for Docker Compose and Render.
- **Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "cloudpulse-backend",
  "version": "0.1.0",
  "timestamp": "2026-12-07T07:15:00Z"
}
```

### `GET /health/ready`
- **Auth:** None
- **Purpose:** Readiness probe verifying active PostgreSQL connectivity (`SELECT 1`).
- **Response (`200 OK` / `503 Service Unavailable`):**
```json
{
  "status": "ready",
  "database": "connected",
  "timestamp": "2026-12-07T07:15:00Z"
}
```

### `GET /metrics`
- **Auth:** None (or optional `METRICS_AUTH_TOKEN` bearer guard in production)
- **Purpose:** Exposes Prometheus metrics (`http_requests_total`, `http_request_duration_seconds`, `cloudpulse_metrics_ingested_total`, `cloudpulse_machines_status`, `cloudpulse_active_alerts`).

---

## 4. Admin Authentication Endpoints

### `POST /api/v1/auth/login`
- **Auth:** None
- **Request:**
```json
{
  "username": "admin",
  "password": "your-strong-password"
}
```
- **Response (`200 OK`):**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 3600
}
```

### `GET /api/v1/auth/me`
- **Auth:** `AdminAuth`
- **Response (`200 OK`):**
```json
{
  "username": "admin",
  "role": "admin"
}
```

---

## 5. Machine Management Endpoints

### `POST /api/v1/machines/register`
- **Auth:** `AdminAuth`
- **Purpose:** Registers a new machine and issues a one-time plaintext agent token.
- **Request:**
```json
{
  "hostname": "PRADNYA-LAPTOP",
  "display_name": "Pradnya Windows Laptop",
  "machine_identifier": "optional-os-guid",
  "heartbeat_timeout_seconds": 45
}
```
- **Response (`201 Created`):**
```json
{
  "machine": {
    "id": "b7b4c2d1-90ef-4c32-8c1e-2f4d9c1b0a11",
    "machine_identifier": "optional-os-guid",
    "hostname": "PRADNYA-LAPTOP",
    "display_name": "Pradnya Windows Laptop",
    "os_name": null,
    "os_version": null,
    "architecture": null,
    "status": "never_reported",
    "agent_token_prefix": "cp_agt_9f3a",
    "heartbeat_timeout_seconds": 45,
    "is_active": true,
    "registered_at": "2026-12-07T07:15:00Z",
    "last_seen_at": null
  },
  "agent_token": "cp_agt_9f3a8c12d4e5...",
  "warning": "Store this token securely. It will not be shown again."
}
```

### `POST /api/v1/machines/{machine_id}/rotate-token`
- **Auth:** `AdminAuth`
- **Purpose:** Invalidates the previous agent token hash and returns a new one-time token.
- **Response (`200 OK`):** `{ "machine_id": "...", "agent_token_prefix": "...", "agent_token": "..." }`

### `GET /api/v1/machines`
- **Auth:** `DashboardReadAuth`
- **Query Params:** `status=all|online|offline|never_reported`, `search=<hostname_or_display_name>`
- **Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "b7b4c2d1-90ef-4c32-8c1e-2f4d9c1b0a11",
      "machine_identifier": "7a2c88e0-...",
      "hostname": "PRADNYA-LAPTOP",
      "display_name": "Pradnya Windows Laptop",
      "os_name": "Windows",
      "os_version": "11",
      "architecture": "AMD64",
      "status": "online",
      "heartbeat_timeout_seconds": 45,
      "is_active": true,
      "registered_at": "2026-12-07T07:15:00Z",
      "last_seen_at": "2026-12-07T07:20:10Z",
      "active_alert_count": 0,
      "latest_metrics": {
        "recorded_at": "2026-12-07T07:20:10Z",
        "cpu_percent": 24.6,
        "ram_percent": 61.2,
        "disk_percent": 48.9,
        "network_bytes_sent": 104857600,
        "network_bytes_recv": 524288000
      }
    }
  ],
  "total": 1
}
```

### `GET /api/v1/machines/{machine_id}`
- **Auth:** `DashboardReadAuth`
- **Purpose:** Returns full machine metadata, computed availability status, latest full metric snapshot, active alerts, and effective thresholds.
- **Response (`200 OK`):** Detailed machine object + `latest_metrics` + `active_alerts` + `thresholds`. (`404` if not found.)

### `PATCH /api/v1/machines/{machine_id}`
- **Auth:** `AdminAuth`
- **Request:** `{ "display_name": "...", "heartbeat_timeout_seconds": 60, "is_active": true }` (all fields optional)
- **Response (`200 OK`):** Updated machine object.

### `DELETE /api/v1/machines/{machine_id}`
- **Auth:** `AdminAuth`
- **Purpose:** Deletes machine and cascades metrics, thresholds, and alerts.
- **Response (`204 No Content`)**

---

## 6. Metrics Ingestion & Analytics Endpoints

### `POST /api/v1/metrics/ingest`
- **Auth:** `AgentAuth` (`Authorization: Bearer <agent_token>`)
- **Purpose:** Receives real `psutil` readings from the monitoring agent, updates `last_seen_at` and OS metadata, persists metrics, and evaluates alert rules.
- **Request:**
```json
{
  "machine_identifier": "7a2c88e0-1234-4567-89ab-cdef01234567",
  "hostname": "PRADNYA-LAPTOP",
  "os_name": "Windows",
  "os_version": "11",
  "architecture": "AMD64",
  "recorded_at": "2026-12-07T07:20:10Z",
  "cpu_percent": 24.6,
  "ram_percent": 61.2,
  "ram_total_bytes": 17179869184,
  "ram_used_bytes": 10514079744,
  "ram_available_bytes": 6665789440,
  "disk_percent": 48.9,
  "disk_total_bytes": 512110190592,
  "disk_used_bytes": 250421883199,
  "disk_available_bytes": 261688307393,
  "network_bytes_sent": 104857600,
  "network_bytes_recv": 524288000
}
```
- **Validation Rules:**
  - `cpu_percent`, `ram_percent`, `disk_percent`: `0.0 <= x <= 100.0`
  - All `*_bytes`: `>= 0`
  - `machine_identifier`: non-empty string; if `machines.machine_identifier` is `NULL`, sets it on first report; if already set and mismatched, rejects with `409 Conflict` (`MACHINE_IDENTIFIER_MISMATCH`) to prevent token reuse across different hosts.
- **Response (`202 Accepted`):**
```json
{
  "status": "accepted",
  "machine_id": "b7b4c2d1-90ef-4c32-8c1e-2f4d9c1b0a11",
  "received_at": "2026-12-07T07:20:11Z",
  "alerts_triggered": 0,
  "alerts_resolved": 0
}
```

### `GET /api/v1/metrics/summary`
- **Auth:** `DashboardReadAuth`
- **Purpose:** Fleet-wide overview stats for dashboard header cards.
- **Response (`200 OK`):**
```json
{
  "total_machines": 1,
  "online_machines": 1,
  "offline_machines": 0,
  "never_reported_machines": 0,
  "active_alerts": 0,
  "avg_cpu_percent": 24.6,
  "avg_ram_percent": 61.2,
  "avg_disk_percent": 48.9,
  "timestamp": "2026-12-07T07:20:15Z"
}
```

### `GET /api/v1/machines/{machine_id}/metrics/current`
- **Auth:** `DashboardReadAuth`
- **Purpose:** Latest single metric snapshot for a machine (`404` if machine missing; `metrics: null` if `never_reported`).

### `GET /api/v1/machines/{machine_id}/metrics/history`
- **Auth:** `DashboardReadAuth`
- **Query Params:**
  - `range`: `15m` | `1h` | `24h` | `7d` (default `1h`)
  - `resource`: `all` | `cpu` | `ram` | `disk` | `network` (default `all`)
- **Response (`200 OK`):**
```json
{
  "machine_id": "b7b4c2d1-90ef-4c32-8c1e-2f4d9c1b0a11",
  "range": "1h",
  "resource": "all",
  "aggregation": "raw",
  "points": [
    {
      "timestamp": "2026-12-07T06:20:10Z",
      "cpu_percent": 21.3,
      "ram_percent": 60.8,
      "disk_percent": 48.9,
      "network_bytes_sent": 104100000,
      "network_bytes_recv": 521000000
    }
  ]
}
```
*(For `24h` and `7d`, `aggregation` is `"bucket_5m"` or `"bucket_1h"` returning averaged percentages and max/last network counters from SQL `date_trunc`.)*

---

## 7. Alert & Threshold Management Endpoints

### `GET /api/v1/thresholds`
- **Auth:** `DashboardReadAuth`
- **Query Params:** `machine_id` (optional UUID; omits or returns both global defaults and machine overrides)
- **Response (`200 OK`):** List of threshold rules.

### `PUT /api/v1/thresholds`
- **Auth:** `AdminAuth`
- **Purpose:** Upserts a global threshold (`machine_id: null`) or machine-specific threshold (`machine_id: "<uuid>"`).
- **Request:**
```json
{
  "machine_id": null,
  "resource_type": "cpu",
  "warning_threshold": 75.0,
  "critical_threshold": 90.0,
  "enabled": true
}
```
- **Validation:** `critical_threshold >= warning_threshold` (when `warning_threshold` is provided).
- **Response (`200 OK`):** Upserted threshold rule.

### `GET /api/v1/alerts`
- **Auth:** `DashboardReadAuth`
- **Query Params:** `status=active|acknowledged|resolved|all`, `machine_id=<uuid>`, `resource_type=cpu|ram|disk`, `severity=warning|critical`, `limit=50`, `offset=0`
- **Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "e1d2c3b4-...",
      "machine_id": "b7b4c2d1-...",
      "machine_hostname": "PRADNYA-LAPTOP",
      "machine_display_name": "Pradnya Windows Laptop",
      "resource_type": "cpu",
      "severity": "critical",
      "status": "active",
      "observed_value": 94.2,
      "threshold_value": 90.0,
      "triggered_at": "2026-12-07T07:10:00Z",
      "acknowledged_at": null,
      "resolved_at": null,
      "resolved_by": null,
      "resolution_note": null
    }
  ],
  "total": 1
}
```

### `POST /api/v1/alerts/{alert_id}/acknowledge`
- **Auth:** `AdminAuth`
- **Request:** `{ "note": "Investigating high build CPU load" }` (optional)
- **Behavior:** Transitions `active -> acknowledged`. Returns `409 Conflict` if already `resolved`.

### `POST /api/v1/alerts/{alert_id}/resolve`
- **Auth:** `AdminAuth`
- **Request:** `{ "note": "Closed runaway process" }` (optional)
- **Behavior:** Transitions `active | acknowledged -> resolved` with `resolved_by = "user"`.
