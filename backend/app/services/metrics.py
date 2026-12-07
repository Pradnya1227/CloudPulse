import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.models.machine import Machine
from app.models.metric import Metric
from app.schemas.metric import MetricIngestRequest
from app.services.alerts import AlertEvaluationResult, evaluate_alerts_for_metric

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MetricIngestOutcome:
    """Result of transactional metric persistence and alert evaluation."""

    metric: Metric
    alert_result: AlertEvaluationResult


def ingest_machine_metrics(
    db: Session,
    machine: Machine,
    payload: MetricIngestRequest,
) -> MetricIngestOutcome:
    """Validate ownership, persist a Metric row, evaluate alerts, and commit atomically."""
    if payload.machine_id is not None and payload.machine_id != machine.id:
        logger.warning(
            "Agent ownership mismatch: authenticated_machine_id=%s payload_machine_id=%s",
            machine.id,
            payload.machine_id,
        )
        raise APIError(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated agent is not authorized to submit metrics for this machine.",
            error_code="MACHINE_OWNERSHIP_MISMATCH",
        )

    if payload.machine_identifier is not None:
        if machine.machine_identifier is None:
            owner = db.scalar(
                select(Machine).where(Machine.machine_identifier == payload.machine_identifier)
            )
            if owner is not None and owner.id != machine.id:
                raise APIError(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="machine_identifier belongs to another registered machine.",
                    error_code="MACHINE_IDENTIFIER_MISMATCH",
                )
            machine.machine_identifier = payload.machine_identifier
        elif payload.machine_identifier != machine.machine_identifier:
            logger.warning(
                "Agent machine_identifier mismatch for machine_id=%s",
                machine.id,
            )
            raise APIError(
                status_code=status.HTTP_409_CONFLICT,
                detail="Submitted machine_identifier does not match the registered machine.",
                error_code="MACHINE_IDENTIFIER_MISMATCH",
            )

    received_at = datetime.now(UTC)

    if payload.hostname is not None:
        machine.hostname = payload.hostname
    if payload.os_name is not None:
        machine.os_name = payload.os_name
    if payload.os_version is not None:
        machine.os_version = payload.os_version
    if payload.architecture is not None:
        machine.architecture = payload.architecture
    machine.last_seen_at = received_at

    metric = Metric(
        machine_id=machine.id,
        recorded_at=payload.recorded_at,
        received_at=received_at,
        cpu_percent=payload.cpu_percent,
        ram_percent=payload.ram_percent,
        ram_total_bytes=payload.ram_total_bytes,
        ram_used_bytes=payload.ram_used_bytes,
        ram_available_bytes=payload.ram_available_bytes,
        disk_percent=payload.disk_percent,
        disk_total_bytes=payload.disk_total_bytes,
        disk_used_bytes=payload.disk_used_bytes,
        disk_available_bytes=payload.disk_available_bytes,
        network_bytes_sent=payload.network_bytes_sent,
        network_bytes_recv=payload.network_bytes_recv,
    )
    db.add(metric)

    alert_result = evaluate_alerts_for_metric(
        db=db,
        machine_id=machine.id,
        metric=metric,
        evaluated_at=received_at,
    )

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(
            "Failed to persist metric for machine_id=%s (%s)",
            machine.id,
            type(exc).__name__,
        )
        raise APIError(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store telemetry metrics.",
            error_code="METRICS_PERSISTENCE_ERROR",
        ) from exc

    db.refresh(metric)
    return MetricIngestOutcome(metric=metric, alert_result=alert_result)
