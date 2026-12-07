from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import create_app
from app.models.alert import Alert
from app.models.alert_threshold import AlertThreshold
from app.models.machine import Machine
from app.models.metric import Metric


@compiles(PG_UUID, "sqlite")
def _compile_pg_uuid_for_sqlite(_type: PG_UUID, _compiler: object, **_kw: object) -> str:
    return "CHAR(36)"


@pytest.fixture(scope="module")
def admin_password_hash() -> str:
    return hash_password("ObsAdminPass!2026")


@pytest.fixture
def obs_test_env(
    monkeypatch: pytest.MonkeyPatch,
    admin_password_hash: str,
) -> Generator[tuple[TestClient, str], None, None]:
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", admin_password_hash)
    monkeypatch.setenv(
        "SECRET_KEY",
        "test_only_jwt_signing_key_with_sufficient_entropy_0123456789abcdef",
    )
    monkeypatch.setenv("PUBLIC_READ_ONLY_DASHBOARD", "false")
    monkeypatch.delenv("METRICS_AUTH_TOKEN", raising=False)

    get_settings.cache_clear()
    settings = get_settings()

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_metadata = MetaData()
    machines_table = Machine.__table__.to_metadata(test_metadata)
    machines_table.c.id.server_default = None
    Metric.__table__.to_metadata(test_metadata)
    thresholds_table = AlertThreshold.__table__.to_metadata(test_metadata)
    thresholds_table.c.id.server_default = None
    alerts_table = Alert.__table__.to_metadata(test_metadata)
    alerts_table.c.id.server_default = None
    test_metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    admin_token, _ = create_access_token(subject=settings.ADMIN_USERNAME, settings=settings)

    with TestClient(app) as client:
        yield client, admin_token

    app.dependency_overrides.clear()
    test_metadata.drop_all(bind=engine)
    engine.dispose()
    get_settings.cache_clear()


def test_metrics_endpoint_exposes_prometheus_series_without_secrets(
    obs_test_env: tuple[TestClient, str],
) -> None:
    client, admin_token = obs_test_env

    # Register machine and ingest a high-CPU metric to populate counters and gauges.
    reg = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"hostname": "OBS-LAPTOP"},
    )
    assert reg.status_code == 201
    agent_token = reg.json()["agent_token"]

    ingest = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={
            "recorded_at": datetime.now(UTC).isoformat(),
            "cpu_percent": 92.0,
            "ram_percent": 50.0,
            "ram_total_bytes": 16_000_000_000,
            "ram_used_bytes": 8_000_000_000,
            "ram_available_bytes": 8_000_000_000,
            "disk_percent": 40.0,
            "disk_total_bytes": 500_000_000_000,
            "disk_used_bytes": 200_000_000_000,
            "disk_available_bytes": 300_000_000_000,
            "network_bytes_sent": 1000,
            "network_bytes_recv": 2000,
        },
    )
    assert ingest.status_code == 202

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "text/plain" in metrics_resp.headers["content-type"]

    body = metrics_resp.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds_bucket" in body
    assert "cloudpulse_metrics_ingested_total" in body
    assert "cloudpulse_alerts_triggered_total" in body
    assert 'cloudpulse_machines_status{status="online"} 1.0' in body
    assert 'cloudpulse_active_alerts{severity="critical"} 1.0' in body
    assert "cloudpulse_database_up 1.0" in body

    # Ensure sensitive values and raw hostnames are never leaked in /metrics output.
    assert agent_token not in body
    assert admin_token not in body
    assert "OBS-LAPTOP" not in body


def test_metrics_endpoint_respects_optional_auth_token(
    obs_test_env: tuple[TestClient, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = obs_test_env
    monkeypatch.setenv("METRICS_AUTH_TOKEN", "scrape-secret-token")
    get_settings.cache_clear()

    unauth = client.get("/metrics")
    assert unauth.status_code == 401
    assert unauth.json()["error_code"] == "INVALID_METRICS_TOKEN"

    auth_ok = client.get(
        "/metrics",
        headers={"Authorization": "Bearer scrape-secret-token"},
    )
    assert auth_ok.status_code == 200
    get_settings.cache_clear()
