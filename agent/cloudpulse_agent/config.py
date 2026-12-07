import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

PLACEHOLDER_TOKEN_MARKERS = ("replace_with", "change_me", "your_agent_token")


class ConfigError(ValueError):
    """Raised when required agent environment configuration is missing or invalid."""


@dataclass(frozen=True)
class AgentConfig:
    """Validated runtime configuration for the CloudPulse monitoring agent."""

    api_url: str
    agent_token: str
    machine_id: uuid.UUID | None
    collection_interval_seconds: float
    http_timeout_seconds: float
    max_retries: int
    retry_base_seconds: float
    disk_path: str
    log_level: str
    machine_id_file: Path

    @property
    def ingest_url(self) -> str:
        return f"{self.api_url}/api/v1/metrics/ingest"


def default_disk_path() -> str:
    """Return the default OS root disk mount for Windows or POSIX hosts."""
    if sys.platform.startswith("win"):
        drive, _ = os.path.splitdrive(sys.executable)
        if drive:
            return f"{drive}\\"
        system_drive = os.environ.get("SystemDrive", "C:")
        return f"{system_drive}\\"
    return "/"


def _parse_positive_float(raw: str, name: str, minimum: float = 0.1) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a valid number, got {raw!r}.") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _parse_non_negative_int(raw: str, name: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}.") from exc
    if value < 0:
        raise ConfigError(f"{name} must be >= 0, got {value}.")
    return value


def load_and_validate_config(env_file: str | Path | None = None) -> AgentConfig:
    """Load environment variables (plus optional .env) and validate all settings."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        default_env = Path.cwd() / ".env"
        if default_env.is_file():
            load_dotenv(dotenv_path=default_env, override=False)

    raw_url = os.environ.get("CLOUDPULSE_API_URL", "").strip().rstrip("/")
    if not raw_url:
        raise ConfigError("CLOUDPULSE_API_URL is required (e.g. http://localhost:8000).")
    parsed_url = urlparse(raw_url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
        raise ConfigError(
            "CLOUDPULSE_API_URL must be a valid http:// or https:// URL with a host."
        )

    raw_token = os.environ.get("CLOUDPULSE_AGENT_TOKEN", "").strip()
    if not raw_token:
        raise ConfigError("CLOUDPULSE_AGENT_TOKEN is required.")
    if not raw_token.startswith("cp_agt_") or len(raw_token) < 16:
        raise ConfigError(
            "CLOUDPULSE_AGENT_TOKEN must be a valid agent token starting with 'cp_agt_'."
        )
    if any(marker in raw_token.lower() for marker in PLACEHOLDER_TOKEN_MARKERS):
        raise ConfigError("CLOUDPULSE_AGENT_TOKEN still contains a placeholder value.")

    raw_machine_id = os.environ.get("CLOUDPULSE_MACHINE_ID", "").strip()
    machine_id: uuid.UUID | None = None
    if raw_machine_id:
        try:
            machine_id = uuid.UUID(raw_machine_id)
        except ValueError as exc:
            raise ConfigError(
                f"CLOUDPULSE_MACHINE_ID must be a valid UUID, got {raw_machine_id!r}."
            ) from exc

    interval = _parse_positive_float(
        os.environ.get("COLLECTION_INTERVAL_SECONDS", "10"),
        "COLLECTION_INTERVAL_SECONDS",
        minimum=1.0,
    )
    http_timeout = _parse_positive_float(
        os.environ.get("HTTP_TIMEOUT_SECONDS", "15"),
        "HTTP_TIMEOUT_SECONDS",
        minimum=1.0,
    )
    max_retries = _parse_non_negative_int(
        os.environ.get("MAX_RETRIES", "3"),
        "MAX_RETRIES",
    )
    retry_base = _parse_positive_float(
        os.environ.get("RETRY_BASE_SECONDS", "2"),
        "RETRY_BASE_SECONDS",
        minimum=0.1,
    )

    disk_path = os.environ.get("AGENT_DISK_PATH", "").strip() or default_disk_path()
    log_level = os.environ.get("AGENT_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    machine_id_file = Path(
        os.environ.get("MACHINE_IDENTIFIER_FILE", ".cloudpulse_machine_id").strip()
        or ".cloudpulse_machine_id"
    )

    return AgentConfig(
        api_url=raw_url,
        agent_token=raw_token,
        machine_id=machine_id,
        collection_interval_seconds=interval,
        http_timeout_seconds=http_timeout,
        max_retries=max_retries,
        retry_base_seconds=retry_base,
        disk_path=disk_path,
        log_level=log_level,
        machine_id_file=machine_id_file,
    )
