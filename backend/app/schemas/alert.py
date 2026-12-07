import math
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ResourceType = Literal["cpu", "ram", "disk"]
AlertSeverity = Literal["warning", "critical"]
AlertStatus = Literal["active", "acknowledged", "resolved"]


class AlertResponse(BaseModel):
    """Alert representation including associated machine identifiers."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    machine_id: uuid.UUID
    machine_hostname: str
    machine_display_name: str | None
    resource_type: ResourceType
    severity: AlertSeverity
    status: AlertStatus
    observed_value: float
    threshold_value: float
    triggered_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    resolved_by: Literal["system_recovery", "user"] | None
    resolution_note: str | None


class AlertListResponse(BaseModel):
    """Paginated alert collection response."""

    items: list[AlertResponse]
    total: int


class AlertActionRequest(BaseModel):
    """Optional note payload for acknowledging or manually resolving an alert."""

    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class ThresholdUpsertRequest(BaseModel):
    """Payload to create or update a global or per-machine alert threshold."""

    machine_id: uuid.UUID | None = None
    resource_type: ResourceType
    warning_threshold: float | None = Field(default=None, gt=0.0, le=100.0)
    critical_threshold: float = Field(..., gt=0.0, le=100.0)
    enabled: bool = True

    @field_validator("warning_threshold", "critical_threshold")
    @classmethod
    def ensure_finite(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("Threshold must be a finite number.")
        return value

    @model_validator(mode="after")
    def validate_critical_gte_warning(self) -> "ThresholdUpsertRequest":
        if (
            self.warning_threshold is not None
            and self.critical_threshold < self.warning_threshold
        ):
            raise ValueError(
                "critical_threshold must be greater than or equal to warning_threshold."
            )
        return self


class ThresholdResponse(BaseModel):
    """Configured global or machine-specific threshold rule."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    machine_id: uuid.UUID | None
    resource_type: ResourceType
    warning_threshold: float | None
    critical_threshold: float
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ThresholdListResponse(BaseModel):
    """Collection of configured threshold rules."""

    items: list[ThresholdResponse]
    total: int
