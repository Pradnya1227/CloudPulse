import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.alert_threshold import AlertThreshold
from app.models.metric import Metric

DEFAULT_THRESHOLDS: dict[str, tuple[float, float]] = {
    "cpu": (75.0, 90.0),
    "ram": (80.0, 90.0),
    "disk": (85.0, 95.0),
}

RESOURCE_EXTRACTORS: tuple[tuple[str, str], ...] = (
    ("cpu", "cpu_percent"),
    ("ram", "ram_percent"),
    ("disk", "disk_percent"),
)


@dataclass(frozen=True)
class EffectiveThreshold:
    """Resolved threshold policy for a single resource on a machine."""

    warning_threshold: float | None
    critical_threshold: float
    enabled: bool


@dataclass(frozen=True)
class AlertEvaluationResult:
    """Counts of alert state transitions produced during a metric ingestion."""

    alerts_triggered: int
    alerts_resolved: int
    triggered_severities: tuple[str, ...] = ()


def _resolve_effective_thresholds(
    db: Session,
    machine_id: uuid.UUID,
) -> dict[str, EffectiveThreshold]:
    rows = list(
        db.scalars(
            select(AlertThreshold).where(
                or_(
                    AlertThreshold.machine_id == machine_id,
                    AlertThreshold.machine_id.is_(None),
                )
            )
        ).all()
    )

    global_rules: dict[str, AlertThreshold] = {}
    machine_rules: dict[str, AlertThreshold] = {}
    for row in rows:
        if row.machine_id is None:
            global_rules[row.resource_type] = row
        else:
            machine_rules[row.resource_type] = row

    effective: dict[str, EffectiveThreshold] = {}
    for resource_type, (default_warn, default_crit) in DEFAULT_THRESHOLDS.items():
        rule = machine_rules.get(resource_type) or global_rules.get(resource_type)
        if rule is not None:
            effective[resource_type] = EffectiveThreshold(
                warning_threshold=rule.warning_threshold,
                critical_threshold=rule.critical_threshold,
                enabled=rule.enabled,
            )
        else:
            effective[resource_type] = EffectiveThreshold(
                warning_threshold=default_warn,
                critical_threshold=default_crit,
                enabled=True,
            )
    return effective


def evaluate_alerts_for_metric(
    db: Session,
    machine_id: uuid.UUID,
    metric: Metric,
    evaluated_at: datetime,
) -> AlertEvaluationResult:
    """Evaluate CPU, RAM, and disk thresholds and stage alert changes in the active transaction."""
    thresholds = _resolve_effective_thresholds(db, machine_id)

    open_alerts_stmt = (
        select(Alert)
        .where(
            Alert.machine_id == machine_id,
            Alert.status.in_(("active", "acknowledged")),
        )
        .with_for_update()
    )
    open_alerts = {
        alert.resource_type: alert for alert in db.scalars(open_alerts_stmt).all()
    }

    alerts_triggered = 0
    alerts_resolved = 0
    triggered_severities: list[str] = []

    for resource_type, attr_name in RESOURCE_EXTRACTORS:
        policy = thresholds[resource_type]
        if not policy.enabled:
            continue

        observed_value = float(getattr(metric, attr_name))
        breached_severity: str | None = None
        breached_threshold: float | None = None

        if observed_value >= policy.critical_threshold:
            breached_severity = "critical"
            breached_threshold = policy.critical_threshold
        elif (
            policy.warning_threshold is not None
            and observed_value >= policy.warning_threshold
        ):
            breached_severity = "warning"
            breached_threshold = policy.warning_threshold

        open_alert = open_alerts.get(resource_type)

        if breached_severity is not None and breached_threshold is not None:
            if open_alert is None:
                db.add(
                    Alert(
                        id=uuid.uuid4(),
                        machine_id=machine_id,
                        resource_type=resource_type,
                        severity=breached_severity,
                        status="active",
                        observed_value=observed_value,
                        threshold_value=breached_threshold,
                        triggered_at=evaluated_at,
                    )
                )
                alerts_triggered += 1
                triggered_severities.append(breached_severity)
            elif open_alert.severity == "warning" and breached_severity == "critical":
                # Escalate existing open alert instead of creating a duplicate.
                open_alert.severity = "critical"
                open_alert.status = "active"
                open_alert.acknowledged_at = None
                open_alert.observed_value = observed_value
                open_alert.threshold_value = breached_threshold
                triggered_severities.append("critical")
        elif open_alert is not None:
            open_alert.status = "resolved"
            open_alert.resolved_at = evaluated_at
            open_alert.resolved_by = "system_recovery"
            alerts_resolved += 1

    return AlertEvaluationResult(
        alerts_triggered=alerts_triggered,
        alerts_resolved=alerts_resolved,
        triggered_severities=tuple(triggered_severities),
    )
