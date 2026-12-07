import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class MetricIngestRequest(BaseModel):
    """Validated telemetry payload submitted by a monitoring agent."""

    model_config = ConfigDict(extra="forbid")

    machine_id: uuid.UUID | None = None
    machine_identifier: str | None = Field(default=None, min_length=1, max_length=128)
    hostname: str | None = Field(default=None, min_length=1, max_length=255)
    os_name: str | None = Field(default=None, min_length=1, max_length=64)
    os_version: str | None = Field(default=None, min_length=1, max_length=128)
    architecture: str | None = Field(default=None, min_length=1, max_length=32)

    recorded_at: datetime

    cpu_percent: float = Field(..., ge=0.0, le=100.0)
    ram_percent: float = Field(..., ge=0.0, le=100.0)
    ram_total_bytes: int = Field(..., gt=0)
    ram_used_bytes: int = Field(..., ge=0)
    ram_available_bytes: int = Field(..., ge=0)

    disk_percent: float = Field(..., ge=0.0, le=100.0)
    disk_total_bytes: int = Field(..., gt=0)
    disk_used_bytes: int = Field(..., ge=0)
    disk_available_bytes: int = Field(..., ge=0)

    network_bytes_sent: int = Field(..., ge=0)
    network_bytes_recv: int = Field(..., ge=0)

    @field_validator("cpu_percent", "ram_percent", "disk_percent")
    @classmethod
    def ensure_finite_percent(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Percentage metric must be a finite number.")
        return value

    @field_validator("machine_identifier", "hostname", "os_name", "os_version", "architecture")
    @classmethod
    def strip_non_empty_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("String field must not be blank.")
        return cleaned

    @field_validator("recorded_at")
    @classmethod
    def normalize_and_validate_recorded_at(cls, value: datetime) -> datetime:
        normalized = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        normalized_utc = normalized.astimezone(UTC)
        if normalized_utc > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("recorded_at cannot be more than 5 minutes in the future.")
        return normalized_utc

    @model_validator(mode="after")
    def validate_byte_consistency(self) -> "MetricIngestRequest":
        if self.ram_used_bytes > self.ram_total_bytes:
            raise ValueError("ram_used_bytes cannot exceed ram_total_bytes.")
        if self.ram_available_bytes > self.ram_total_bytes:
            raise ValueError("ram_available_bytes cannot exceed ram_total_bytes.")
        if self.disk_used_bytes > self.disk_total_bytes:
            raise ValueError("disk_used_bytes cannot exceed disk_total_bytes.")
        if self.disk_available_bytes > self.disk_total_bytes:
            raise ValueError("disk_available_bytes cannot exceed disk_total_bytes.")
        return self


class MetricIngestResponse(BaseModel):
    """Confirmation response returned after transactional metric storage."""

    status: Literal["accepted"] = "accepted"
    metric_id: int
    machine_id: uuid.UUID
    received_at: datetime
    alerts_triggered: int = 0
    alerts_resolved: int = 0


HistoryRange = Literal["15m", "1h", "24h", "7d"]
HistoryResource = Literal["all", "cpu", "ram", "disk", "network"]
AggregationType = Literal["raw", "bucket_5m", "bucket_1h"]


class MetricHistorySummary(BaseModel):
    """Summary utilization statistics across the requested time window."""

    sample_count: int
    avg_cpu_percent: float | None = None
    avg_ram_percent: float | None = None
    avg_disk_percent: float | None = None
    max_cpu_percent: float | None = None
    max_ram_percent: float | None = None
    max_disk_percent: float | None = None


class MetricHistoryPoint(BaseModel):
    """Single raw or aggregated time-series point."""

    timestamp: datetime
    cpu_percent: float | None = None
    ram_percent: float | None = None
    disk_percent: float | None = None
    network_bytes_sent: int | None = None
    network_bytes_recv: int | None = None
    sample_count: int = 1


class MetricHistoryResponse(BaseModel):
    """Historical metrics and summary analytics response for a machine."""

    machine_id: uuid.UUID
    range: HistoryRange
    resource: HistoryResource
    aggregation: AggregationType
    aggregation_interval_seconds: int | None
    window_start: datetime
    window_end: datetime
    limit: int
    truncated: bool
    summary: MetricHistorySummary
    points: list[MetricHistoryPoint]
