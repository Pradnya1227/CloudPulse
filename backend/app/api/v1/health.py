import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.health import HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def liveness_check() -> HealthResponse:
    """Return service liveness status without hitting external dependencies."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="cloudpulse-backend",
        version=settings.APP_VERSION,
        timestamp=datetime.now(UTC),
    )


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness_check(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ReadinessResponse:
    """Verify PostgreSQL connectivity before marking the instance ready."""
    try:
        db.execute(text("SELECT 1"))
        return ReadinessResponse(
            status="ready",
            database="connected",
            timestamp=datetime.now(UTC),
        )
    except SQLAlchemyError as exc:
        logger.warning("Readiness check failed: database unreachable (%s)", type(exc).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            database="disconnected",
            timestamp=datetime.now(UTC),
        )
