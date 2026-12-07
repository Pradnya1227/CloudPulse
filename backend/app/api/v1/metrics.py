import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.metrics import (
    ALERTS_RESOLVED_TOTAL,
    ALERTS_TRIGGERED_TOTAL,
    METRICS_INGESTED_TOTAL,
)
from app.core.security import AdminPrincipal, get_current_agent_machine, require_dashboard_read
from app.db.session import get_db
from app.models.machine import Machine
from app.schemas.metric import (
    HistoryRange,
    HistoryResource,
    MetricHistoryResponse,
    MetricIngestRequest,
    MetricIngestResponse,
)
from app.services.analytics import get_machine_metric_history
from app.services.metrics import ingest_machine_metrics

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.post(
    "/ingest",
    response_model=MetricIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def ingest_metrics(
    payload: MetricIngestRequest,
    machine: Annotated[Machine, Depends(get_current_agent_machine)],
    db: Annotated[Session, Depends(get_db)],
) -> MetricIngestResponse:
    """Authenticate an agent and transactionally store a telemetry snapshot."""
    outcome = ingest_machine_metrics(db=db, machine=machine, payload=payload)
    metric = outcome.metric
    alert_result = outcome.alert_result

    METRICS_INGESTED_TOTAL.inc()
    for sev in alert_result.triggered_severities:
        ALERTS_TRIGGERED_TOTAL.labels(severity=sev).inc()
    if alert_result.alerts_resolved > 0:
        ALERTS_RESOLVED_TOTAL.labels(resolved_by="system_recovery").inc(
            alert_result.alerts_resolved
        )
    logger.info(
        "Ingested metric id=%s for machine_id=%s cpu=%.1f%% ram=%.1f%% disk=%.1f%% "
        "alerts_triggered=%d alerts_resolved=%d",
        metric.id,
        machine.id,
        metric.cpu_percent,
        metric.ram_percent,
        metric.disk_percent,
        alert_result.alerts_triggered,
        alert_result.alerts_resolved,
    )
    return MetricIngestResponse(
        status="accepted",
        metric_id=metric.id,
        machine_id=machine.id,
        received_at=metric.received_at,
        alerts_triggered=alert_result.alerts_triggered,
        alerts_resolved=alert_result.alerts_resolved,
    )


@router.get(
    "/{machine_id}/history",
    response_model=MetricHistoryResponse,
    status_code=status.HTTP_200_OK,
)
def get_metric_history(
    machine_id: uuid.UUID,
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
    time_range: Annotated[HistoryRange, Query(alias="range")] = "1h",
    resource: HistoryResource = "all",
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
) -> MetricHistoryResponse:
    """Retrieve historical metrics and summary analytics for a registered machine."""
    return get_machine_metric_history(
        db=db,
        machine_id=machine_id,
        time_range=time_range,
        resource=resource,
        limit=limit,
    )
