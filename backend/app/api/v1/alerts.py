import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.core.metrics import ALERTS_RESOLVED_TOTAL
from app.core.security import AdminPrincipal, get_current_admin, require_dashboard_read
from app.db.session import get_db
from app.models.alert import Alert
from app.models.machine import Machine
from app.schemas.alert import (
    AlertActionRequest,
    AlertListResponse,
    AlertResponse,
    AlertSeverity,
    ResourceType,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _to_alert_response(alert: Alert, machine: Machine) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        machine_id=alert.machine_id,
        machine_hostname=machine.hostname,
        machine_display_name=machine.display_name,
        resource_type=alert.resource_type,
        severity=alert.severity,
        status=alert.status,
        observed_value=alert.observed_value,
        threshold_value=alert.threshold_value,
        triggered_at=alert.triggered_at,
        acknowledged_at=alert.acknowledged_at,
        resolved_at=alert.resolved_at,
        resolved_by=alert.resolved_by,
        resolution_note=alert.resolution_note,
    )


def _get_alert_with_machine_or_404(db: Session, alert_id: uuid.UUID) -> tuple[Alert, Machine]:
    row = db.execute(
        select(Alert, Machine)
        .join(Machine, Alert.machine_id == Machine.id)
        .where(Alert.id == alert_id)
    ).first()
    if row is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found.",
            error_code="ALERT_NOT_FOUND",
        )
    return row[0], row[1]


@router.get("", response_model=AlertListResponse, status_code=status.HTTP_200_OK)
def list_alerts(
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[
        Literal["active", "acknowledged", "resolved", "all"],
        Query(alias="status"),
    ] = "all",
    machine_id: uuid.UUID | None = None,
    resource_type: ResourceType | None = None,
    severity: AlertSeverity | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AlertListResponse:
    """List alerts with optional status, machine, resource, and severity filters."""
    conditions = []
    if status_filter != "all":
        conditions.append(Alert.status == status_filter)
    if machine_id is not None:
        conditions.append(Alert.machine_id == machine_id)
    if resource_type is not None:
        conditions.append(Alert.resource_type == resource_type)
    if severity is not None:
        conditions.append(Alert.severity == severity)

    total = db.scalar(select(func.count(Alert.id)).where(*conditions)) or 0
    rows = db.execute(
        select(Alert, Machine)
        .join(Machine, Alert.machine_id == Machine.id)
        .where(*conditions)
        .order_by(Alert.triggered_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [_to_alert_response(alert, machine) for alert, machine in rows]
    return AlertListResponse(items=items, total=total)


@router.get("/{alert_id}", response_model=AlertResponse, status_code=status.HTTP_200_OK)
def get_alert_detail(
    alert_id: uuid.UUID,
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
) -> AlertResponse:
    """Retrieve a single alert by ID."""
    alert, machine = _get_alert_with_machine_or_404(db, alert_id)
    return _to_alert_response(alert, machine)


@router.post(
    "/{alert_id}/acknowledge",
    response_model=AlertResponse,
    status_code=status.HTTP_200_OK,
)
def acknowledge_alert(
    alert_id: uuid.UUID,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[AlertActionRequest | None, Body()] = None,
) -> AlertResponse:
    """Acknowledge an active alert."""
    alert, machine = _get_alert_with_machine_or_404(db, alert_id)
    if alert.status == "resolved":
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot acknowledge an alert that is already resolved.",
            error_code="ALERT_ALREADY_RESOLVED",
        )

    if alert.status == "active":
        alert.status = "acknowledged"
        alert.acknowledged_at = datetime.now(UTC)

    if payload is not None and payload.note is not None:
        alert.resolution_note = payload.note

    db.commit()
    db.refresh(alert)
    logger.info("Acknowledged alert id=%s machine_id=%s", alert.id, alert.machine_id)
    return _to_alert_response(alert, machine)


@router.post("/{alert_id}/resolve", response_model=AlertResponse, status_code=status.HTTP_200_OK)
def resolve_alert(
    alert_id: uuid.UUID,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[AlertActionRequest | None, Body()] = None,
) -> AlertResponse:
    """Manually resolve an active or acknowledged alert."""
    alert, machine = _get_alert_with_machine_or_404(db, alert_id)
    if alert.status == "resolved":
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            detail="Alert is already resolved.",
            error_code="ALERT_ALREADY_RESOLVED",
        )

    alert.status = "resolved"
    alert.resolved_at = datetime.now(UTC)
    alert.resolved_by = "user"
    if payload is not None and payload.note is not None:
        alert.resolution_note = payload.note

    db.commit()
    db.refresh(alert)
    ALERTS_RESOLVED_TOTAL.labels(resolved_by="user").inc()
    logger.info("Manually resolved alert id=%s machine_id=%s", alert.id, alert.machine_id)
    return _to_alert_response(alert, machine)
