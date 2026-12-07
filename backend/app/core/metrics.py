from datetime import UTC, datetime

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.alert import Alert
from app.models.machine import Machine
from app.services.availability import compute_machine_status

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the CloudPulse API",
    labelnames=("method", "path", "status_code"),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

METRICS_INGESTED_TOTAL = Counter(
    "cloudpulse_metrics_ingested_total",
    "Total telemetry metric snapshots successfully ingested",
)

ALERTS_TRIGGERED_TOTAL = Counter(
    "cloudpulse_alerts_triggered_total",
    "Total alerts triggered during telemetry ingestion",
    labelnames=("severity",),
)

ALERTS_RESOLVED_TOTAL = Counter(
    "cloudpulse_alerts_resolved_total",
    "Total alerts resolved",
    labelnames=("resolved_by",),
)

MACHINES_STATUS_GAUGE = Gauge(
    "cloudpulse_machines_status",
    "Current count of registered machines by availability status",
    labelnames=("status",),
)

ACTIVE_ALERTS_GAUGE = Gauge(
    "cloudpulse_active_alerts",
    "Current count of open alerts (active or acknowledged) by severity",
    labelnames=("severity",),
)

DATABASE_UP_GAUGE = Gauge(
    "cloudpulse_database_up",
    "Database connectivity health indicator (1 = connected, 0 = disconnected)",
)


def refresh_db_gauges(db: Session, settings: Settings) -> None:
    """Refresh machine availability, active alert, and database gauges on scrape."""
    try:
        db.execute(text("SELECT 1"))
        DATABASE_UP_GAUGE.set(1)
    except SQLAlchemyError:
        DATABASE_UP_GAUGE.set(0)
        return

    now = datetime.now(UTC)
    status_counts = {"online": 0, "offline": 0, "never_reported": 0}
    machines = db.execute(
        select(Machine.last_seen_at, Machine.heartbeat_timeout_seconds)
    ).all()
    for last_seen_at, timeout_override in machines:
        computed = compute_machine_status(
            last_seen_at=last_seen_at,
            heartbeat_timeout_seconds=timeout_override,
            settings=settings,
            now=now,
        )
        status_counts[computed] += 1

    for status_name, count in status_counts.items():
        MACHINES_STATUS_GAUGE.labels(status=status_name).set(count)

    severity_counts = {"warning": 0, "critical": 0}
    alert_rows = db.execute(
        select(Alert.severity, func.count(Alert.id))
        .where(Alert.status.in_(("active", "acknowledged")))
        .group_by(Alert.severity)
    ).all()
    for severity_name, count in alert_rows:
        if severity_name in severity_counts:
            severity_counts[severity_name] = int(count)

    for severity_name, count in severity_counts.items():
        ACTIVE_ALERTS_GAUGE.labels(severity=severity_name).set(count)


def render_prometheus_metrics(db: Session, settings: Settings) -> tuple[bytes, str]:
    """Refresh operational gauges and serialize Prometheus metrics exposition."""
    refresh_db_gauges(db=db, settings=settings)
    return generate_latest(), CONTENT_TYPE_LATEST
