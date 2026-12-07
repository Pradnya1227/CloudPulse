import uuid
from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine, select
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
    """Compute one bcrypt hash per module so tests stay fast."""
    return hash_password("Module4AdminPass!2026")


@pytest.fixture
def alert_test_env(
    monkeypatch: pytest.MonkeyPatch,
    admin_password_hash: str,
) -> Generator[tuple[TestClient, sessionmaker[Session], str], None, None]:
    """Provide an isolated SQLite DB with all 4 tables, seeded global defaults, and admin JWT."""
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", admin_password_hash)
    monkeypatch.setenv(
        "SECRET_KEY",
        "test_only_jwt_signing_key_with_sufficient_entropy_0123456789abcdef",
    )
    monkeypatch.setenv("PUBLIC_READ_ONLY_DASHBOARD", "false")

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

    # Seed approved default global thresholds matching migration 0001.
    with TestingSessionLocal() as db:
        db.add_all(
            [
                AlertThreshold(
                    id=uuid.uuid4(),
                    machine_id=None,
                    resource_type="cpu",
                    warning_threshold=75.0,
                    critical_threshold=90.0,
                    enabled=True,
                ),
                AlertThreshold(
                    id=uuid.uuid4(),
                    machine_id=None,
                    resource_type="ram",
                    warning_threshold=80.0,
                    critical_threshold=90.0,
                    enabled=True,
                ),
                AlertThreshold(
                    id=uuid.uuid4(),
                    machine_id=None,
                    resource_type="disk",
                    warning_threshold=85.0,
                    critical_threshold=95.0,
                    enabled=True,
                ),
            ]
        )
        db.commit()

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
        yield client, TestingSessionLocal, admin_token

    app.dependency_overrides.clear()
    test_metadata.drop_all(bind=engine)
    engine.dispose()
    get_settings.cache_clear()


def _register_machine(
    client: TestClient,
    admin_token: str,
    hostname: str,
    display_name: str | None = None,
) -> tuple[str, str]:
    resp = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"hostname": hostname, "display_name": display_name},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["machine"]["id"], data["agent_token"]


def _ingest(
    client: TestClient,
    agent_token: str,
    cpu: float = 20.0,
    ram: float = 40.0,
    disk: float = 50.0,
) -> dict[str, object]:
    resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={
            "recorded_at": datetime.now(UTC).isoformat(),
            "cpu_percent": cpu,
            "ram_percent": ram,
            "ram_total_bytes": 16_000_000_000,
            "ram_used_bytes": 6_400_000_000,
            "ram_available_bytes": 9_600_000_000,
            "disk_percent": disk,
            "disk_total_bytes": 500_000_000_000,
            "disk_used_bytes": 250_000_000_000,
            "disk_available_bytes": 250_000_000_000,
            "network_bytes_sent": 1000,
            "network_bytes_recv": 2000,
        },
    )
    assert resp.status_code == 202
    return resp.json()


def test_warning_and_critical_alert_creation_using_defaults(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = alert_test_env
    machine_id, agent_token = _register_machine(
        client,
        admin_token,
        "ALERT-HOST-1",
        "Primary Server",
    )

    ingest_body = _ingest(client, agent_token, cpu=78.0, ram=92.5, disk=86.0)
    assert ingest_body["alerts_triggered"] == 3
    assert ingest_body["alerts_resolved"] == 0

    alerts_resp = client.get(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"machine_id": machine_id},
    )
    assert alerts_resp.status_code == 200
    items = alerts_resp.json()["items"]
    assert alerts_resp.json()["total"] == 3

    by_resource = {item["resource_type"]: item for item in items}
    assert by_resource["cpu"]["severity"] == "warning"
    assert by_resource["cpu"]["threshold_value"] == 75.0
    assert by_resource["cpu"]["observed_value"] == 78.0
    assert by_resource["cpu"]["status"] == "active"

    assert by_resource["ram"]["severity"] == "critical"
    assert by_resource["ram"]["threshold_value"] == 90.0
    assert by_resource["ram"]["observed_value"] == 92.5

    assert by_resource["disk"]["severity"] == "warning"
    assert by_resource["disk"]["threshold_value"] == 85.0
    assert by_resource["disk"]["observed_value"] == 86.0


def test_duplicate_prevention_and_warning_to_critical_escalation(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = alert_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "ESCALATE-HOST")

    # 1. Cross warning threshold -> 1 warning alert created.
    first = _ingest(client, agent_token, cpu=76.0)
    assert first["alerts_triggered"] == 1

    # 2. Stay in warning range -> no duplicate alert created.
    second = _ingest(client, agent_token, cpu=82.0)
    assert second["alerts_triggered"] == 0

    # 3. Cross critical threshold -> escalate existing warning instead of creating duplicate.
    third = _ingest(client, agent_token, cpu=94.0)
    assert third["alerts_triggered"] == 0

    # 4. Stay critical -> still only 1 open alert.
    fourth = _ingest(client, agent_token, cpu=97.0)
    assert fourth["alerts_triggered"] == 0

    with session_factory() as db:
        rows = list(
            db.scalars(
                select(Alert).where(Alert.machine_id == uuid.UUID(machine_id))
            ).all()
        )
        assert len(rows) == 1
        assert rows[0].resource_type == "cpu"
        assert rows[0].severity == "critical"
        assert rows[0].status == "active"
        assert rows[0].observed_value == 94.0
        assert rows[0].threshold_value == 90.0


def test_automatic_resolution_on_recovery(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = alert_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "RECOVERY-HOST")

    trig = _ingest(client, agent_token, cpu=91.0)
    assert trig["alerts_triggered"] == 1

    rec = _ingest(client, agent_token, cpu=55.0)
    assert rec["alerts_resolved"] == 1

    resolved_list = client.get(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"machine_id": machine_id, "status": "resolved"},
    )
    assert resolved_list.status_code == 200
    assert resolved_list.json()["total"] == 1
    resolved_alert = resolved_list.json()["items"][0]
    assert resolved_alert["resolved_by"] == "system_recovery"
    assert resolved_alert["resolved_at"] is not None

    # A subsequent spike creates a fresh active alert without colliding with resolved history.
    re_trigger = _ingest(client, agent_token, cpu=79.0)
    assert re_trigger["alerts_triggered"] == 1


def test_global_threshold_update_and_machine_override(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = alert_test_env
    machine_a_id, token_a = _register_machine(client, admin_token, "GLOBAL-HOST")
    machine_b_id, token_b = _register_machine(client, admin_token, "OVERRIDE-HOST")

    # Lower global CPU threshold to warning=60%, critical=80%.
    global_upd = client.put(
        "/api/v1/thresholds",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "machine_id": None,
            "resource_type": "cpu",
            "warning_threshold": 60.0,
            "critical_threshold": 80.0,
            "enabled": True,
        },
    )
    assert global_upd.status_code == 200
    assert global_upd.json()["warning_threshold"] == 60.0

    # Set higher machine-specific CPU override for Machine B: warning=85%, critical=95%.
    override_upd = client.put(
        "/api/v1/thresholds",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "machine_id": machine_b_id,
            "resource_type": "cpu",
            "warning_threshold": 85.0,
            "critical_threshold": 95.0,
            "enabled": True,
        },
    )
    assert override_upd.status_code == 200
    assert override_upd.json()["machine_id"] == machine_b_id

    # Invalid threshold (critical < warning) rejected.
    bad_thresh = client.put(
        "/api/v1/thresholds",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "machine_id": None,
            "resource_type": "cpu",
            "warning_threshold": 90.0,
            "critical_threshold": 70.0,
            "enabled": True,
        },
    )
    assert bad_thresh.status_code == 422

    # 70% CPU triggers warning on Machine A (global 60%) but NOT on Machine B (override 85%).
    res_a = _ingest(client, token_a, cpu=70.0)
    res_b_ok = _ingest(client, token_b, cpu=70.0)
    assert res_a["alerts_triggered"] == 1
    assert res_b_ok["alerts_triggered"] == 0

    # 88% CPU triggers warning on Machine B against its 85% override.
    res_b_warn = _ingest(client, token_b, cpu=88.0)
    assert res_b_warn["alerts_triggered"] == 1

    all_thresh = client.get(
        "/api/v1/thresholds",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert all_thresh.status_code == 200
    assert all_thresh.json()["total"] == 4


def test_alert_listing_detail_acknowledgement_and_manual_resolve(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = alert_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "ACK-HOST", "Ack Laptop")

    _ingest(client, agent_token, cpu=93.0, ram=82.0)

    filtered = client.get(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"severity": "critical", "resource_type": "cpu", "machine_id": machine_id},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    alert_id = filtered.json()["items"][0]["id"]
    assert filtered.json()["items"][0]["machine_display_name"] == "Ack Laptop"

    detail = client.get(
        f"/api/v1/alerts/{alert_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == alert_id

    ack = client.post(
        f"/api/v1/alerts/{alert_id}/acknowledge",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"note": "Investigating compile job"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"
    assert ack.json()["acknowledged_at"] is not None
    assert ack.json()["resolution_note"] == "Investigating compile job"

    res = client.post(
        f"/api/v1/alerts/{alert_id}/resolve",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"note": "Killed runaway process"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"
    assert res.json()["resolved_by"] == "user"

    # Acknowledging an already resolved alert returns 409 Conflict.
    ack_after_resolve = client.post(
        f"/api/v1/alerts/{alert_id}/acknowledge",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ack_after_resolve.status_code == 409
    assert ack_after_resolve.json()["error_code"] == "ALERT_ALREADY_RESOLVED"


def test_alert_and_threshold_endpoints_require_admin_auth(
    alert_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, _ = alert_test_env
    fake_id = uuid.uuid4()

    assert client.get("/api/v1/alerts").status_code == 401
    assert client.get(f"/api/v1/alerts/{fake_id}").status_code == 401
    assert client.post(f"/api/v1/alerts/{fake_id}/acknowledge").status_code == 401
    assert client.post(f"/api/v1/alerts/{fake_id}/resolve").status_code == 401
    assert client.get("/api/v1/thresholds").status_code == 401
    assert (
        client.put(
            "/api/v1/thresholds",
            json={"resource_type": "cpu", "warning_threshold": 70, "critical_threshold": 90},
        ).status_code
        == 401
    )
