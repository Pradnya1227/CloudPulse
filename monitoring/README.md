# CloudPulse Observability (Prometheus & Grafana)

This directory contains the Prometheus scrape configuration and pre-provisioned Grafana datasources and dashboards for observing the CloudPulse FastAPI backend.

## 1. Monitoring Architecture

```text
FastAPI Backend (GET /metrics)
        ^
        |  HTTP scrape every 15s (Docker internal network: backend:8000)
        |
Prometheus (127.0.0.1:9090)
        ^
        |  PromQL datasource (http://prometheus:9090)
        |
Grafana (127.0.0.1:3000)
```

- **Zero PII / Zero Secrets:** Prometheus labels only use FastAPI route templates (e.g., `/api/v1/machines/{machine_id}`), HTTP methods, status codes, alert severity, and machine availability buckets (`online`, `offline`, `never_reported`). Tokens, passwords, and hostnames are never exposed.
- **Loopback-Only Host Binding:** Both Prometheus (`127.0.0.1:9090`) and Grafana (`127.0.0.1:3000`) bind exclusively to localhost in `docker-compose.yml` so they are never exposed on public network interfaces.

## 2. Exposed Backend Metrics (`/metrics`)

- `http_requests_total{method, path, status_code}` — Total API requests by matched route template and status code.
- `http_request_duration_seconds_bucket{method, path, le}` — Request latency histogram.
- `cloudpulse_metrics_ingested_total` — Counter of telemetry snapshots accepted via `POST /api/v1/metrics/ingest`.
- `cloudpulse_alerts_triggered_total{severity}` — Counter of triggered/escalated alerts (`warning`, `critical`).
- `cloudpulse_alerts_resolved_total{resolved_by}` — Counter of resolved alerts (`system_recovery`, `user`).
- `cloudpulse_machines_status{status}` — Live gauge of registered machines (`online`, `offline`, `never_reported`).
- `cloudpulse_active_alerts{severity}` — Live gauge of open alerts (`warning`, `critical`).
- `cloudpulse_database_up` — Database connectivity gauge (`1` connected, `0` disconnected).

## 3. Starting & Stopping Monitoring Services

Ensure root `.env` defines `SECRET_KEY`, `ADMIN_PASSWORD_HASH`, and `GRAFANA_ADMIN_PASSWORD` (copy from `.env.example`):

```powershell
# Start full local stack (PostgreSQL, FastAPI, Prometheus, Grafana)
docker compose up -d

# Start or restart only Prometheus and Grafana (after backend is healthy)
docker compose up -d prometheus grafana

# Stop monitoring containers without deleting data volumes
docker compose stop prometheus grafana

# Stop full stack (preserves cloudpulse_pgdata, cloudpulse_prometheus_data, cloudpulse_grafana_data)
docker compose down
```

## 4. Accessing Prometheus & Grafana

- **Prometheus UI & Targets:** `http://127.0.0.1:9090` -> **Status -> Targets** (`cloudpulse-backend` should show `UP`).
- **Grafana UI:** `http://127.0.0.1:3000` (sign in with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` from `.env`).
- **Pre-Provisioned Dashboard:** **Dashboards -> CloudPulse -> CloudPulse Backend & Infrastructure Observability**.

## 5. Troubleshooting

1. **Grafana container exits on startup:** Verify `GRAFANA_ADMIN_PASSWORD` is set in root `.env`.
2. **Prometheus target `cloudpulse-backend` shows `DOWN`:** Check `docker compose ps` and `docker compose logs backend` to ensure `/health/ready` is passing, and confirm `METRICS_AUTH_TOKEN` is blank in local `.env` (or configured in `prometheus.yml`).
3. **No data in Grafana panels:** Confirm `time` range in the top-right corner of Grafana includes the last 15 minutes and wait 15–30 seconds for two scrape intervals to populate `rate(...[5m])` queries.
