import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from cloudpulse_agent.client import AgentHTTPClient
from cloudpulse_agent.collector import SystemMetricsCollector
from cloudpulse_agent.config import AgentConfig, ConfigError, load_and_validate_config
from cloudpulse_agent.logger import TokenRedactingFilter
from cloudpulse_agent.main import main, run_agent


def _make_config(
    tmp_path: Path,
    api_url: str = "https://cloudpulse.example.com",
    token: str = "cp_agt_test_valid_token_1234567890",
    machine_id: uuid.UUID | None = None,
    max_retries: int = 2,
) -> AgentConfig:
    return AgentConfig(
        api_url=api_url,
        agent_token=token,
        machine_id=machine_id,
        collection_interval_seconds=10.0,
        http_timeout_seconds=5.0,
        max_retries=max_retries,
        retry_base_seconds=0.01,
        disk_path="C:\\",
        log_level="INFO",
        machine_id_file=tmp_path / ".cloudpulse_machine_id",
    )


def _mock_psutil(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("psutil.cpu_percent", lambda interval=None: 33.4 if interval else 0.0)
    monkeypatch.setattr(
        "psutil.virtual_memory",
        lambda: SimpleNamespace(
            percent=64.5,
            total=17_179_869_184,
            used=11_081_015_623,
            available=6_098_853_561,
        ),
    )
    monkeypatch.setattr(
        "psutil.disk_usage",
        lambda _path: SimpleNamespace(
            percent=51.2,
            total=512_110_190_592,
            used=262_200_417_583,
            free=249_909_773_009,
        ),
    )
    monkeypatch.setattr(
        "psutil.net_io_counters",
        lambda: SimpleNamespace(bytes_sent=1_234_567, bytes_recv=7_654_321),
    )
    monkeypatch.setattr("socket.gethostname", lambda: "PRADNYA-LAPTOP")
    monkeypatch.setattr("platform.system", lambda: "Windows")
    monkeypatch.setattr("platform.release", lambda: "11")
    monkeypatch.setattr("platform.machine", lambda: "AMD64")


def test_collector_collects_and_formats_payload(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    machine_uuid = uuid.uuid4()
    collector = SystemMetricsCollector(
        disk_path="C:\\",
        machine_id=machine_uuid,
        machine_id_file=tmp_path / ".cloudpulse_machine_id",
        cpu_sample_interval=0.1,
    )
    collector.warm_up()
    payload = collector.collect()

    expected_keys = {
        "machine_id",
        "machine_identifier",
        "hostname",
        "os_name",
        "os_version",
        "architecture",
        "recorded_at",
        "cpu_percent",
        "ram_percent",
        "ram_total_bytes",
        "ram_used_bytes",
        "ram_available_bytes",
        "disk_percent",
        "disk_total_bytes",
        "disk_used_bytes",
        "disk_available_bytes",
        "network_bytes_sent",
        "network_bytes_recv",
    }
    assert set(payload.keys()) == expected_keys
    assert payload["machine_id"] == str(machine_uuid)
    assert payload["hostname"] == "PRADNYA-LAPTOP"
    assert payload["os_name"] == "Windows"
    assert payload["os_version"] == "11"
    assert payload["architecture"] == "AMD64"
    assert payload["cpu_percent"] == 33.4
    assert payload["ram_percent"] == 64.5
    assert payload["disk_percent"] == 51.2
    assert payload["network_bytes_sent"] == 1_234_567
    assert payload["network_bytes_recv"] == 7_654_321
    parsed_ts = datetime.fromisoformat(payload["recorded_at"])
    assert parsed_ts.tzinfo is not None


def test_http_submission_sends_bearer_token_and_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = request.content
        return httpx.Response(
            202,
            json={
                "status": "accepted",
                "metric_id": 101,
                "machine_id": str(uuid.uuid4()),
                "alerts_triggered": 0,
                "alerts_resolved": 0,
            },
        )

    config = _make_config(tmp_path)
    mock_httpx = httpx.Client(transport=httpx.MockTransport(handler))
    client = AgentHTTPClient(config=config, http_client=mock_httpx)
    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id_file=config.machine_id_file,
    )
    result = client.send_metrics(collector.collect(), stop_event=threading.Event())

    assert result.success is True
    assert result.status_code == 202
    assert captured["url"] == "https://cloudpulse.example.com/api/v1/metrics/ingest"
    assert captured["auth"] == f"Bearer {config.agent_token}"
    mock_httpx.close()


def test_http_retry_recovers_after_transient_failures(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("Temporary network error", request=request)
        if attempts == 2:
            return httpx.Response(503, json={"detail": "Service starting"})
        return httpx.Response(202, json={"status": "accepted", "machine_id": str(uuid.uuid4())})

    config = _make_config(tmp_path, max_retries=3)
    mock_httpx = httpx.Client(transport=httpx.MockTransport(handler))
    client = AgentHTTPClient(config=config, http_client=mock_httpx)
    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id_file=config.machine_id_file,
    )
    result = client.send_metrics(collector.collect(), stop_event=threading.Event())

    assert result.success is True
    assert result.status_code == 202
    assert attempts == 3
    mock_httpx.close()


def test_http_does_not_retry_on_invalid_credentials(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"detail": "Invalid or inactive agent token."})

    config = _make_config(tmp_path, max_retries=3)
    mock_httpx = httpx.Client(transport=httpx.MockTransport(handler))
    client = AgentHTTPClient(config=config, http_client=mock_httpx)
    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id_file=config.machine_id_file,
    )
    result = client.send_metrics(collector.collect(), stop_event=threading.Event())

    assert result.success is False
    assert result.status_code == 401
    assert result.retryable is False
    assert attempts == 1
    mock_httpx.close()


def test_http_handles_exhausted_timeout_without_crashing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("Timed out", request=request)

    config = _make_config(tmp_path, max_retries=2)
    mock_httpx = httpx.Client(transport=httpx.MockTransport(handler))
    client = AgentHTTPClient(config=config, http_client=mock_httpx)
    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id_file=config.machine_id_file,
    )
    result = client.send_metrics(collector.collect(), stop_event=threading.Event())

    assert result.success is False
    assert result.retryable is True
    assert attempts == 3
    mock_httpx.close()


@pytest.mark.parametrize(
    "env_overrides",
    [
        {"CLOUDPULSE_API_URL": "", "CLOUDPULSE_AGENT_TOKEN": "cp_agt_valid_1234567890"},
        {
            "CLOUDPULSE_API_URL": "ftp://invalid",
            "CLOUDPULSE_AGENT_TOKEN": "cp_agt_valid_1234567890",
        },
        {"CLOUDPULSE_API_URL": "http://localhost:8000", "CLOUDPULSE_AGENT_TOKEN": ""},
        {
            "CLOUDPULSE_API_URL": "http://localhost:8000",
            "CLOUDPULSE_AGENT_TOKEN": "bad_prefix_12345",
        },
        {
            "CLOUDPULSE_API_URL": "http://localhost:8000",
            "CLOUDPULSE_AGENT_TOKEN": "cp_agt_replace_with_token",
        },
        {
            "CLOUDPULSE_API_URL": "http://localhost:8000",
            "CLOUDPULSE_AGENT_TOKEN": "cp_agt_valid_1234567890",
            "CLOUDPULSE_MACHINE_ID": "not-a-uuid",
        },
        {
            "CLOUDPULSE_API_URL": "http://localhost:8000",
            "CLOUDPULSE_AGENT_TOKEN": "cp_agt_valid_1234567890",
            "COLLECTION_INTERVAL_SECONDS": "0",
        },
    ],
)
def test_invalid_configuration_rejected(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    env_overrides: dict[str, str],
) -> None:
    for key in (
        "CLOUDPULSE_API_URL",
        "CLOUDPULSE_AGENT_TOKEN",
        "CLOUDPULSE_MACHINE_ID",
        "COLLECTION_INTERVAL_SECONDS",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, val in env_overrides.items():
        monkeypatch.setenv(key, val)

    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")

    with pytest.raises(ConfigError):
        load_and_validate_config(env_file=empty_env)

    assert main(env_file=empty_env) == 1


def test_graceful_shutdown_closes_client_and_stops_loop(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _mock_psutil(monkeypatch)
    stop_event = threading.Event()
    sent_count = 0
    closed = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal sent_count
        sent_count += 1
        stop_event.set()
        return httpx.Response(202, json={"status": "accepted", "machine_id": str(uuid.uuid4())})

    config = _make_config(tmp_path)

    class TrackingClient(AgentHTTPClient):
        def close(self) -> None:
            nonlocal closed
            closed = True
            super().close()

    mock_httpx = httpx.Client(transport=httpx.MockTransport(handler))
    client = TrackingClient(config=config, http_client=mock_httpx)
    collector = SystemMetricsCollector(
        disk_path=config.disk_path,
        machine_id_file=config.machine_id_file,
    )

    run_agent(config=config, collector=collector, client=client, stop_event=stop_event)
    assert sent_count == 1
    assert closed is True
    mock_httpx.close()


def test_log_filter_redacts_agent_tokens() -> None:
    secret = "cp_agt_super_secret_token_987654321"
    redactor = TokenRedactingFilter(secret_token=secret)
    record = logging.LogRecord(
        name="cloudpulse_agent",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"Failed request with token {secret}",
        args=(),
        exc_info=None,
    )
    redactor.filter(record)
    assert secret not in record.msg
    assert "cp_agt_***REDACTED***" in record.msg
