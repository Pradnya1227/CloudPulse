import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


class MachineRegisterRequest(BaseModel):
    """Request payload for registering a new monitored machine."""

    hostname: str = Field(..., min_length=1, max_length=255)
    display_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("display_name", "name", "machine_name"),
        max_length=255,
    )
    os_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("os_name", "operating_system"),
        max_length=64,
    )
    os_version: str | None = Field(default=None, max_length=128)
    architecture: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=500)
    machine_identifier: str | None = Field(default=None, max_length=128)
    heartbeat_timeout_seconds: int | None = Field(default=None, gt=0, le=86400)

    @field_validator("hostname")
    @classmethod
    def validate_hostname(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("hostname must not be blank")
        return cleaned

    @field_validator(
        "display_name",
        "os_name",
        "os_version",
        "architecture",
        "description",
        "machine_identifier",
    )
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class MachineUpdateRequest(BaseModel):
    """Partial update payload for machine metadata, heartbeat timeout, or token revocation."""

    display_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("display_name", "name", "machine_name"),
        max_length=255,
    )
    description: str | None = Field(default=None, max_length=500)
    heartbeat_timeout_seconds: int | None = Field(default=None, gt=0, le=86400)
    is_active: bool | None = None

    @field_validator("display_name", "description")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class MachineResponse(BaseModel):
    """Public machine representation (never includes agent_token_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    machine_identifier: str | None
    hostname: str
    display_name: str | None
    description: str | None
    os_name: str | None
    os_version: str | None
    architecture: str | None
    status: Literal["never_reported", "online", "offline"]
    agent_token_prefix: str
    heartbeat_timeout_seconds: int | None
    is_active: bool
    registered_at: datetime
    last_seen_at: datetime | None


class MachineListItem(MachineResponse):
    """Machine summary item returned by list and detail endpoints."""

    active_alert_count: int = 0
    latest_metrics: dict[str, Any] | None = None


class MachineListResponse(BaseModel):
    """Collection response for registered machines."""

    items: list[MachineListItem]
    total: int


class MachineRegisterResponse(BaseModel):
    """Registration response containing the one-time plaintext agent token."""

    machine: MachineResponse
    agent_token: str
    warning: str = "Store this token securely. It will not be shown again."


class RotateTokenResponse(BaseModel):
    """Token rotation response containing the replacement one-time plaintext token."""

    machine_id: uuid.UUID
    agent_token_prefix: str
    agent_token: str
    warning: str = "Store this token securely. It will not be shown again."
