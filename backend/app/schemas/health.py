from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness health check response."""

    status: Literal["ok"]
    service: str
    version: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Readiness probe response reflecting database connectivity."""

    status: Literal["ready", "not_ready"]
    database: Literal["connected", "disconnected"]
    timestamp: datetime
