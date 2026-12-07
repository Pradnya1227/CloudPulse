# CloudPulse – Database Schema

**Engine:** PostgreSQL 16 (Local Docker & Neon Serverless PostgreSQL)  
**ORM & Migrations:** SQLAlchemy 2.0 + Alembic  
**Timezone Standard:** All timestamps stored in UTC (`TIMESTAMP WITH TIME ZONE` / `TIMESTAMPTZ`).

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    machines ||--o{ metrics : "reports"
    machines ||--o{ alerts : "triggers"
    machines ||--o{ alert_thresholds : "overrides (optional)"

    machines {
        uuid id PK
        varchar machine_identifier UK
        varchar hostname
        varchar display_name
        varchar os_name
        varchar os_version
        varchar architecture
        varchar agent_token_hash UK
        varchar agent_token_prefix
        integer heartbeat_timeout_seconds
        boolean is_active
        timestamptz registered_at
        timestamptz last_seen_at
    }

    metrics {
        bigint id PK
        uuid machine_id FK
        timestamptz recorded_at
        timestamptz received_at
        real cpu_percent
        real ram_percent
        bigint ram_total_bytes
        bigint ram_used_bytes
        bigint ram_available_bytes
        real disk_percent
        bigint disk_total_bytes
        bigint disk_used_bytes
        bigint disk_available_bytes
        bigint network_bytes_sent
        bigint network_bytes_recv
    }

    alert_thresholds {
        uuid id PK
        uuid machine_id FK
        varchar resource_type
        real warning_threshold
        real critical_threshold
        boolean enabled
        timestamptz created_at
        timestamptz updated_at
    }

    alerts {
        uuid id PK
        uuid machine_id FK
        varchar resource_type
        varchar severity
        varchar status
        real observed_value
        real threshold_value
        timestamptz triggered_at
        timestamptz acknowledged_at
        timestamptz resolved_at
        varchar resolved_by
        text resolution_note
    }
```

---

## 2. Table Specifications

### 2.1 `machines`
Stores registered host machines and hashed agent authentication credentials.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY, DEFAULT gen_random_uuid()` | Internal surrogate machine ID |
| `machine_identifier` | `VARCHAR(128)` | `UNIQUE, NULLABLE` | Stable OS-derived identifier reported by agent (e.g., Windows `MachineGuid` or `/etc/machine-id`); populated/verified on first agent report if not pre-supplied |
| `hostname` | `VARCHAR(255)` | `NOT NULL` | Hostname provided at registration and updated from agent telemetry |
| `display_name` | `VARCHAR(255)` | `NULLABLE` | Friendly label shown in dashboard (e.g., `"Pradnya Windows Laptop"`) |
| `os_name` | `VARCHAR(64)` | `NULLABLE` | OS name reported by agent (e.g., `Windows`, `Linux`) |
| `os_version` | `VARCHAR(128)` | `NULLABLE` | OS release/version string |
| `architecture` | `VARCHAR(32)` | `NULLABLE` | CPU architecture (e.g., `AMD64`, `x86_64`, `arm64`) |
| `agent_token_hash` | `VARCHAR(64)` | `UNIQUE, NOT NULL` | Hex-encoded SHA-256 hash of the agent Bearer token |
| `agent_token_prefix` | `VARCHAR(16)` | `NOT NULL` | Non-secret prefix (e.g., `cp_agt_a1b2`) for safe identification in UI |
| `heartbeat_timeout_seconds` | `INTEGER` | `NULLABLE, CHECK (> 0)` | Optional per-machine timeout override; falls back to global default (`45s`) |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Allows disabling an agent without deleting historical telemetry |
| `registered_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | When the machine was registered |
| `last_seen_at` | `TIMESTAMPTZ` | `NULLABLE` | UTC timestamp of last accepted metric ingestion; `NULL` denotes `never_reported` |

**Indexes:**
- `uq_machines_agent_token_hash` (`agent_token_hash`)
- `uq_machines_machine_identifier` (`machine_identifier`)
- `ix_machines_last_seen_at` (`last_seen_at`)

---

### 2.2 `metrics`
Stores time-series system resource utilization snapshots collected by `psutil`.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Monotonically increasing metric row ID |
| `machine_id` | `UUID` | `NOT NULL, FK -> machines.id ON DELETE CASCADE` | Originating machine |
| `recorded_at` | `TIMESTAMPTZ` | `NOT NULL` | Timestamp captured by the monitoring agent on the host |
| `received_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Timestamp received by FastAPI backend |
| `cpu_percent` | `REAL` | `NOT NULL, CHECK (cpu_percent >= 0 AND cpu_percent <= 100)` | System CPU utilization (%) |
| `ram_percent` | `REAL` | `NOT NULL, CHECK (ram_percent >= 0 AND ram_percent <= 100)` | Physical RAM utilization (%) |
| `ram_total_bytes` | `BIGINT` | `NOT NULL, CHECK (ram_total_bytes >= 0)` | Total physical RAM in bytes |
| `ram_used_bytes` | `BIGINT` | `NOT NULL, CHECK (ram_used_bytes >= 0)` | Used physical RAM in bytes |
| `ram_available_bytes` | `BIGINT` | `NOT NULL, CHECK (ram_available_bytes >= 0)` | Available physical RAM in bytes |
| `disk_percent` | `REAL` | `NOT NULL, CHECK (disk_percent >= 0 AND disk_percent <= 100)` | Monitored disk volume utilization (%) |
| `disk_total_bytes` | `BIGINT` | `NOT NULL, CHECK (disk_total_bytes >= 0)` | Total disk space in bytes |
| `disk_used_bytes` | `BIGINT` | `NOT NULL, CHECK (disk_used_bytes >= 0)` | Used disk space in bytes |
| `disk_available_bytes` | `BIGINT` | `NOT NULL, CHECK (disk_available_bytes >= 0)` | Free/available disk space in bytes |
| `network_bytes_sent` | `BIGINT` | `NOT NULL, CHECK (network_bytes_sent >= 0)` | Cumulative network bytes sent |
| `network_bytes_recv` | `BIGINT` | `NOT NULL, CHECK (network_bytes_recv >= 0)` | Cumulative network bytes received |

**Indexes:**
- `ix_metrics_machine_recorded_at` (`machine_id, recorded_at DESC`) — primary index for current-state lookup (`LIMIT 1`) and range scans (`15m`, `1h`, `24h`, `7d`).
- `ix_metrics_recorded_at` (`recorded_at DESC`) — supports retention pruning and global time-window queries.

---

### 2.3 `alert_thresholds`
Stores global default thresholds (`machine_id IS NULL`) and optional per-machine overrides (`machine_id IS NOT NULL`).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY, DEFAULT gen_random_uuid()` | Threshold rule ID |
| `machine_id` | `UUID` | `NULLABLE, FK -> machines.id ON DELETE CASCADE` | `NULL` = global default; non-null = machine override |
| `resource_type` | `VARCHAR(16)` | `NOT NULL, CHECK (resource_type IN ('cpu', 'ram', 'disk'))` | Target metric resource |
| `warning_threshold` | `REAL` | `NULLABLE, CHECK (warning_threshold > 0 AND warning_threshold <= 100)` | Warning trigger percentage |
| `critical_threshold` | `REAL` | `NOT NULL, CHECK (critical_threshold > 0 AND critical_threshold <= 100)` | Critical trigger percentage (must be `>= warning_threshold` if warning set) |
| `enabled` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Enables/disables rule evaluation |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last modification timestamp |

**Indexes & Constraints:**
- `uq_threshold_global_resource`: `UNIQUE (resource_type) WHERE machine_id IS NULL`
- `uq_threshold_machine_resource`: `UNIQUE (machine_id, resource_type) WHERE machine_id IS NOT NULL`

**Initial Seed Defaults (via Alembic migration):**
- `cpu`: warning `75.0`, critical `90.0`, enabled `true`
- `ram`: warning `80.0`, critical `90.0`, enabled `true`
- `disk`: warning `85.0`, critical `95.0`, enabled `true`

---

### 2.4 `alerts`
Tracks generated threshold violations, acknowledgments, and recoveries.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY, DEFAULT gen_random_uuid()` | Alert ID |
| `machine_id` | `UUID` | `NOT NULL, FK -> machines.id ON DELETE CASCADE` | Affected machine |
| `resource_type` | `VARCHAR(16)` | `NOT NULL, CHECK (resource_type IN ('cpu', 'ram', 'disk'))` | Violated resource |
| `severity` | `VARCHAR(16)` | `NOT NULL, CHECK (severity IN ('warning', 'critical'))` | Current severity level |
| `status` | `VARCHAR(16)` | `NOT NULL, CHECK (status IN ('active', 'acknowledged', 'resolved'))` | Lifecycle status |
| `observed_value` | `REAL` | `NOT NULL` | Utilization % that triggered/escalated the alert |
| `threshold_value` | `REAL` | `NOT NULL` | Configured threshold % that was exceeded |
| `triggered_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | When the condition first crossed threshold |
| `acknowledged_at` | `TIMESTAMPTZ` | `NULLABLE` | When an operator acknowledged the alert |
| `resolved_at` | `TIMESTAMPTZ` | `NULLABLE` | When the alert recovered or was manually resolved |
| `resolved_by` | `VARCHAR(32)` | `NULLABLE, CHECK (resolved_by IN ('system_recovery', 'user'))` | Source of resolution |
| `resolution_note` | `TEXT` | `NULLABLE` | Optional operator note on acknowledge/resolve |

**Indexes & Constraints:**
- `uq_alerts_open_machine_resource`: `UNIQUE (machine_id, resource_type) WHERE status IN ('active', 'acknowledged')` — guarantees at the database level that duplicate alerts cannot be created while a condition remains continuously active.
- `ix_alerts_status_triggered_at` (`status, triggered_at DESC`) — accelerates active alert queries and recent alerts feeds.
- `ix_alerts_machine_triggered_at` (`machine_id, triggered_at DESC`) — accelerates machine detail alert history.

---

## 3. Storage Sizing & Retention Notes (Neon Free Tier)

- **Row footprint (`metrics`):** ~104 bytes of column data + ~24-byte tuple header + index overhead (~180–220 bytes/row total).
- **Ingestion volume at 10s interval (1 machine):** `8,640` rows/day -> `~60,480` rows/week -> `~12–15 MB/week` including indexes.
- **Retention Strategy:** A configurable `METRICS_RETENTION_DAYS` setting (default `30` days) enables periodic cleanup of old raw rows so Neon's `0.5 GB` free-tier limit is never unexpectedly exhausted.
