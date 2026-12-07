import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import APIError
from app.core.metrics import render_prometheus_metrics
from app.db.session import get_db

router = APIRouter(tags=["observability"])
_metrics_bearer = HTTPBearer(auto_error=False)


@router.get("/metrics", include_in_schema=True)
def prometheus_metrics(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_metrics_bearer)],
) -> Response:
    """Expose Prometheus-formatted application and operational metrics."""
    expected = settings.METRICS_AUTH_TOKEN
    if expected:
        provided = credentials.credentials if credentials else ""
        if (
            credentials is None
            or credentials.scheme.lower() != "bearer"
            or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
        ):
            raise APIError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing metrics scrape token.",
                error_code="INVALID_METRICS_TOKEN",
                headers={"WWW-Authenticate": "Bearer"},
            )

    payload, content_type = render_prometheus_metrics(db=db, settings=settings)
    return Response(content=payload, media_type=content_type)
