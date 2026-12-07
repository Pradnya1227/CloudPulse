import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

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
    """Compute one bcrypt hash per module so tests stay fast."""
    return hash_password("Module5AdminPass!2026")


@pytest.fixture
def history_test_env(
    monkeypatch: pytest.MonkeyPatch,
    admin_password_hash: str,
) -> Generator[tuple[TestClient, sessionmaker[Session], str], None, None]:
    """Provide an isolated SQLite DB with all tables, TestClient, and admin JWT."""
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


def _register_machine(client: TestClient, admin_token: str, hostname: str) -> str:
    resp = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"hostname": hostname},
    )
    assert resp.status_code == 201
    return resp.json()["machine"]["id"]


def _insert_metric(
    db: Session,
    machine_id: uuid.UUID,
    recorded_at: datetime,
    cpu: float,
    ram: float,
    disk: float,
    net_sent: int = 1000,
    net_recv: int = 2000,
) -> None:
    db.add(
        Metric(
            machine_id=machine_id,
            recorded_at=recorded_at,
            received_at=recorded_at,
            cpu_percent=cpu,
            ram_percent=ram,
            ram_total_bytes=16_000_000_000,
            ram_used_bytes=8_000_000_000,
            ram_available_bytes=8_000_000_000,
            disk_percent=disk,
            disk_total_bytes=500_000_000_000,
            disk_used_bytes=250_000_000_000,
            disk_available_bytes=250_000_000_000,
            network_bytes_sent=net_sent,
            network_bytes_recv=net_recv,
        )
    )


def test_history_supported_time_ranges(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "RANGE-HOST")
    mid = uuid.UUID(machine_id)
    now = datetime.now(UTC).replace(second=0, microsecond=0)

    offsets = [
        (timedelta(minutes=5), 20.0),
        (timedelta(minutes=30), 30.0),
        (timedelta(hours=6), 40.0),
        (timedelta(days=3), 50.0),
        (timedelta(days=10), 99.0),  # Outside 7d window
    ]
    with session_factory() as db:
        for delta, cpu in offsets:
            _insert_metric(db, mid, now - delta, cpu=cpu, ram=50.0, disk=40.0)
        db.commit()

    r15 = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "15m"},
    )
    assert r15.status_code == 200
    assert r15.json()["aggregation"] == "raw"
    assert r15.json()["aggregation_interval_seconds"] is None
    assert [p["cpu_percent"] for p in r15.json()["points"]] == [20.0]

    r1h = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "1h"},
    )
    assert r1h.status_code == 200
    assert r1h.json()["aggregation"] == "raw"
    assert [p["cpu_percent"] for p in r1h.json()["points"]] == [30.0, 20.0]

    r24h = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "24h"},
    )
    assert r24h.status_code == 200
    assert r24h.json()["aggregation"] == "bucket_5m"
    assert r24h.json()["aggregation_interval_seconds"] == 300
    assert r24h.json()["summary"]["sample_count"] == 3
    assert len(r24h.json()["points"]) == 3

    r7d = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "7d"},
    )
    assert r7d.status_code == 200
    assert r7d.json()["aggregation"] == "bucket_1h"
    assert r7d.json()["aggregation_interval_seconds"] == 3600
    assert r7d.json()["summary"]["sample_count"] == 4
    assert r7d.json()["summary"]["max_cpu_percent"] == 50.0


def test_history_empty_history(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "EMPTY-HOST")

    resp = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "1h"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["points"] == []
    assert body["truncated"] is False
    assert body["summary"] == {
        "sample_count": 0,
        "avg_cpu_percent": None,
        "avg_ram_percent": None,
        "avg_disk_percent": None,
        "max_cpu_percent": None,
        "max_ram_percent": None,
        "max_disk_percent": None,
    }


def test_history_aggregation_and_summary_statistics(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "AGG-HOST")
    mid = uuid.UUID(machine_id)

    # Align inside one deterministic 5-minute bucket 2 hours ago.
    now = datetime.now(UTC)
    bucket_base = datetime.fromtimestamp((int(now.timestamp()) // 300) * 300, tz=UTC) - timedelta(
        hours=2
    )
    with session_factory() as db:
        _insert_metric(db, mid, bucket_base + timedelta(seconds=10), 20.0, 30.0, 10.0, 100, 200)
        _insert_metric(db, mid, bucket_base + timedelta(seconds=20), 40.0, 50.0, 20.0, 300, 400)
        _insert_metric(db, mid, bucket_base + timedelta(seconds=30), 60.0, 70.0, 30.0, 500, 600)
        _insert_metric(db, mid, bucket_base + timedelta(seconds=40), 80.0, 90.0, 40.0, 700, 800)
        db.commit()

    resp = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "24h"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["aggregation"] == "bucket_5m"
    assert len(body["points"]) == 1

    point = body["points"][0]
    assert point["sample_count"] == 4
    assert point["cpu_percent"] == 50.0
    assert point["ram_percent"] == 60.0
    assert point["disk_percent"] == 25.0
    assert point["network_bytes_sent"] == 700
    assert point["network_bytes_recv"] == 800

    assert body["summary"] == {
        "sample_count": 4,
        "avg_cpu_percent": 50.0,
        "avg_ram_percent": 60.0,
        "avg_disk_percent": 25.0,
        "max_cpu_percent": 80.0,
        "max_ram_percent": 90.0,
        "max_disk_percent": 40.0,
    }


def test_history_invalid_range_and_unknown_machine(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "VALID-HOST")

    bad_range = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "30d"},
    )
    assert bad_range.status_code == 422

    unknown_machine = client.get(
        f"/api/v1/metrics/{uuid.uuid4()}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "1h"},
    )
    assert unknown_machine.status_code == 404
    assert unknown_machine.json()["error_code"] == "MACHINE_NOT_FOUND"


def test_history_authorization_and_public_read_only_flag(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "AUTH-HISTORY-HOST")

    # Default PUBLIC_READ_ONLY_DASHBOARD=false -> unauthenticated rejected.
    unauth = client.get(f"/api/v1/metrics/{machine_id}/history")
    assert unauth.status_code == 401
    assert unauth.json()["error_code"] == "MISSING_TOKEN"

    # Toggle PUBLIC_READ_ONLY_DASHBOARD=true -> unauthenticated read allowed.
    monkeypatch.setenv("PUBLIC_READ_ONLY_DASHBOARD", "true")
    get_settings.cache_clear()
    public_ok = client.get(f"/api/v1/metrics/{machine_id}/history")
    assert public_ok.status_code == 200
    get_settings.cache_clear()


def test_history_large_dataset_response_limits(
    history_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = history_test_env
    machine_id = _register_machine(client, admin_token, "LARGE-HOST")
    mid = uuid.UUID(machine_id)

    now = datetime.now(UTC)
    with session_factory() as db:
        for i in range(60):
            ts = now - timedelta(seconds=(60 - i) * 10)
            _insert_metric(db, mid, ts, cpu=float(i % 100), ram=50.0, disk=40.0)
        db.commit()

    bounded = client.get(
        f"/api/v1/metrics/{machine_id}/history",
        headers={"Authorization": f"Bearer {admin_token}"},
        params={"range": "15m", "limit": 25},
    )
    assert bounded.status_code == 200
    body = bounded.json()
    assert body["limit"] == 25
    assert body["truncated"] is True
    assert len(body["points"]) == 25
    assert body["summary"]["sample_count"] == 60
    # Returned points are the newest 25 in chronological order (cpu 35..59).
    assert body["points"][0]["cpu_percent"] == 35.0
    assert body["points"][-1]["cpu_percent"] == 59.0
