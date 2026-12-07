import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import APIError
from app.core.security import (
    AdminPrincipal,
    generate_agent_token,
    get_current_admin,
    require_dashboard_read,
)
from app.db.session import get_db
from app.models.machine import Machine
from app.schemas.machine import (
    MachineListItem,
    MachineListResponse,
    MachineRegisterRequest,
    MachineRegisterResponse,
    MachineResponse,
    MachineUpdateRequest,
    RotateTokenResponse,
)
from app.services.availability import compute_machine_status

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/machines", tags=["machines"])


def _to_machine_response(
    machine: Machine,
    settings: Settings,
    now: datetime,
) -> MachineResponse:
    computed_status = compute_machine_status(
        last_seen_at=machine.last_seen_at,
        heartbeat_timeout_seconds=machine.heartbeat_timeout_seconds,
        settings=settings,
        now=now,
    )
    return MachineResponse(
        id=machine.id,
        machine_identifier=machine.machine_identifier,
        hostname=machine.hostname,
        display_name=machine.display_name,
        description=machine.description,
        os_name=machine.os_name,
        os_version=machine.os_version,
        architecture=machine.architecture,
        status=computed_status,
        agent_token_prefix=machine.agent_token_prefix,
        heartbeat_timeout_seconds=machine.heartbeat_timeout_seconds,
        is_active=machine.is_active,
        registered_at=machine.registered_at,
        last_seen_at=machine.last_seen_at,
    )


def _to_machine_list_item(
    machine: Machine,
    settings: Settings,
    now: datetime,
) -> MachineListItem:
    base = _to_machine_response(machine, settings, now)
    return MachineListItem(
        **base.model_dump(),
        active_alert_count=0,
        latest_metrics=None,
    )


def _get_machine_or_404(db: Session, machine_id: uuid.UUID) -> Machine:
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Machine not found.",
            error_code="MACHINE_NOT_FOUND",
        )
    return machine


@router.post(
    "/register",
    response_model=MachineRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_machine(
    payload: MachineRegisterRequest,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MachineRegisterResponse:
    """Register a new machine and return a one-time plaintext agent token."""
    if payload.machine_identifier is not None:
        existing = db.scalar(
            select(Machine).where(Machine.machine_identifier == payload.machine_identifier)
        )
        if existing is not None:
            raise APIError(
                status_code=status.HTTP_409_CONFLICT,
                detail="A machine with this machine_identifier is already registered.",
                error_code="DUPLICATE_MACHINE",
            )

    raw_token, token_prefix, token_hash = generate_agent_token()

    machine = Machine(
        id=uuid.uuid4(),
        machine_identifier=payload.machine_identifier,
        hostname=payload.hostname,
        display_name=payload.display_name,
        description=payload.description,
        os_name=payload.os_name,
        os_version=payload.os_version,
        architecture=payload.architecture,
        agent_token_hash=token_hash,
        agent_token_prefix=token_prefix,
        heartbeat_timeout_seconds=payload.heartbeat_timeout_seconds,
        is_active=True,
        last_seen_at=None,
    )
    db.add(machine)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            detail="A machine with this machine_identifier is already registered.",
            error_code="DUPLICATE_MACHINE",
        ) from exc

    db.refresh(machine)
    logger.info(
        "Registered machine id=%s hostname=%r token_prefix=%s",
        machine.id,
        machine.hostname,
        machine.agent_token_prefix,
    )
    now = datetime.now(UTC)
    return MachineRegisterResponse(
        machine=_to_machine_response(machine, settings, now),
        agent_token=raw_token,
    )


@router.get("", response_model=MachineListResponse, status_code=status.HTTP_200_OK)
def list_machines(
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    status_filter: Annotated[
        Literal["all", "online", "offline", "never_reported"],
        Query(alias="status"),
    ] = "all",
    search: Annotated[str | None, Query(max_length=255)] = None,
) -> MachineListResponse:
    """List registered machines with dynamically computed availability status."""
    stmt = select(Machine).order_by(Machine.registered_at.desc())
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Machine.hostname.ilike(pattern),
                Machine.display_name.ilike(pattern),
            )
        )

    machines = list(db.scalars(stmt).all())
    now = datetime.now(UTC)
    items = [_to_machine_list_item(machine, settings, now) for machine in machines]

    if status_filter != "all":
        items = [item for item in items if item.status == status_filter]

    return MachineListResponse(items=items, total=len(items))


@router.get("/{machine_id}", response_model=MachineListItem, status_code=status.HTTP_200_OK)
def get_machine_detail(
    machine_id: uuid.UUID,
    _viewer: Annotated[AdminPrincipal | None, Depends(require_dashboard_read)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MachineListItem:
    """Retrieve a single registered machine and its current availability status."""
    machine = _get_machine_or_404(db, machine_id)
    now = datetime.now(UTC)
    return _to_machine_list_item(machine, settings, now)


@router.post(
    "/{machine_id}/rotate-token",
    response_model=RotateTokenResponse,
    status_code=status.HTTP_200_OK,
)
def rotate_machine_token(
    machine_id: uuid.UUID,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> RotateTokenResponse:
    """Invalidate the previous agent token and issue a new one-time token."""
    machine = _get_machine_or_404(db, machine_id)
    raw_token, token_prefix, token_hash = generate_agent_token()
    machine.agent_token_hash = token_hash
    machine.agent_token_prefix = token_prefix
    db.commit()
    db.refresh(machine)

    logger.info(
        "Rotated agent token for machine id=%s new_prefix=%s",
        machine.id,
        machine.agent_token_prefix,
    )
    return RotateTokenResponse(
        machine_id=machine.id,
        agent_token_prefix=machine.agent_token_prefix,
        agent_token=raw_token,
    )


@router.patch("/{machine_id}", response_model=MachineResponse, status_code=status.HTTP_200_OK)
def update_machine(
    machine_id: uuid.UUID,
    payload: MachineUpdateRequest,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MachineResponse:
    """Update machine display metadata, heartbeat timeout, or active/revoked state."""
    machine = _get_machine_or_404(db, machine_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(machine, field, value)

    db.commit()
    db.refresh(machine)
    logger.info("Updated machine id=%s fields=%s", machine.id, sorted(updates.keys()))
    return _to_machine_response(machine, settings, datetime.now(UTC))


@router.delete("/{machine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_machine(
    machine_id: uuid.UUID,
    _admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Delete a registered machine and cascade associated telemetry and alerts."""
    machine = _get_machine_or_404(db, machine_id)
    db.delete(machine)
    db.commit()
    logger.info("Deleted machine id=%s", machine_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
