from datetime import UTC, datetime
from typing import Literal

from app.core.config import Settings

MachineStatus = Literal["never_reported", "online", "offline"]


def compute_machine_status(
    last_seen_at: datetime | None,
    heartbeat_timeout_seconds: int | None,
    settings: Settings,
    now: datetime | None = None,
) -> MachineStatus:
    """Derive machine availability status from last_seen_at and configured timeout."""
    if last_seen_at is None:
        return "never_reported"

    current_time = now or datetime.now(UTC)
    seen_at = last_seen_at if last_seen_at.tzinfo is not None else last_seen_at.replace(tzinfo=UTC)
    timeout = (
        heartbeat_timeout_seconds
        if heartbeat_timeout_seconds is not None
        else settings.DEFAULT_HEARTBEAT_TIMEOUT_SECONDS
    )

    if (current_time - seen_at).total_seconds() <= timeout:
        return "online"
    return "offline"
