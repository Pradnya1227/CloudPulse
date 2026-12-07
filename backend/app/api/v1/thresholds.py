import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.core.security import AdminPrincipal, get_current_admin, require_dashboard_read
from app.db.session import get_db
from app.models.alert_threshold import AlertThreshold
from app.models.machine import Machine
from app.schemas.alert import (
    ThresholdListResponse,
    ThresholdResponse,
    ThresholdUpsertRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/thresholds", tags=["thresholds"])


@router.get("", response_model=ThresholdListResponse, status_code=status.HTTP_200_OK)
def list_thresholds(
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
    machine_id: uuid.UUID | None = None,
) -> ThresholdListResponse:
    """List global default thresholds and optional machine-specific overrides."""
    stmt = select(AlertThreshold).order_by(
        AlertThreshold.machine_id.is_not(None),
        AlertThreshold.resource_type.asc(),
    )
    if machine_id is not None:
        stmt = stmt.where(AlertThreshold.machine_id == machine_id)

    rows = list(db.scalars(stmt).all())
    items = [ThresholdResponse.model_validate(row) for row in rows]
    return ThresholdListResponse(items=items, total=len(items))


@router.put("", response_model=ThresholdResponse, status_code=status.HTTP_200_OK)
def upsert_threshold(
    payload: ThresholdUpsertRequest,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> ThresholdResponse:
    """Create or update a global (machine_id=null) or machine-specific alert threshold."""
    if payload.machine_id is not None:
        machine = db.get(Machine, payload.machine_id)
        if machine is None:
            raise APIError(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Machine not found.",
                error_code="MACHINE_NOT_FOUND",
            )
        existing_stmt = select(AlertThreshold).where(
            AlertThreshold.machine_id == payload.machine_id,
            AlertThreshold.resource_type == payload.resource_type,
        )
    else:
        existing_stmt = select(AlertThreshold).where(
            AlertThreshold.machine_id.is_(None),
            AlertThreshold.resource_type == payload.resource_type,
        )

    existing = db.scalar(existing_stmt)
    now = datetime.now(UTC)

    if existing is not None:
        existing.warning_threshold = payload.warning_threshold
        existing.critical_threshold = payload.critical_threshold
        existing.enabled = payload.enabled
        existing.updated_at = now
        threshold = existing
    else:
        threshold = AlertThreshold(
            id=uuid.uuid4(),
            machine_id=payload.machine_id,
            resource_type=payload.resource_type,
            warning_threshold=payload.warning_threshold,
            critical_threshold=payload.critical_threshold,
            enabled=payload.enabled,
            created_at=now,
            updated_at=now,
        )
        db.add(threshold)

    db.commit()
    db.refresh(threshold)
    logger.info(
        "Upserted threshold resource=%s machine_id=%s warning=%s critical=%s enabled=%s",
        threshold.resource_type,
        threshold.machine_id,
        threshold.warning_threshold,
        threshold.critical_threshold,
        threshold.enabled,
    )
    return ThresholdResponse.model_validate(threshold)
