import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.exc import OperationalError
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
    return hash_password("Module3AdminPass!2026")


@pytest.fixture
def ingest_test_env(
    monkeypatch: pytest.MonkeyPatch,
    admin_password_hash: str,
) -> Generator[tuple[TestClient, sessionmaker[Session], str], None, None]:
    """Provide an isolated SQLite DB with Machine + Metric tables and an admin JWT."""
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


def _register_machine(
    client: TestClient,
    admin_token: str,
    hostname: str,
    machine_identifier: str | None = None,
) -> tuple[str, str]:
    payload: dict[str, str] = {"hostname": hostname}
    if machine_identifier is not None:
        payload["machine_identifier"] = machine_identifier

    resp = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=payload,
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["machine"]["id"], data["agent_token"]


def _valid_metric_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "machine_identifier": "win-guid-laptop-01",
        "hostname": "PRADNYA-LAPTOP",
        "os_name": "Windows",
        "os_version": "11",
        "architecture": "AMD64",
        "recorded_at": datetime.now(UTC).isoformat(),
        "cpu_percent": 27.5,
        "ram_percent": 62.0,
        "ram_total_bytes": 17179869184,
        "ram_used_bytes": 10651518894,
        "ram_available_bytes": 6528350290,
        "disk_percent": 49.5,
        "disk_total_bytes": 512110190592,
        "disk_used_bytes": 253494544343,
        "disk_available_bytes": 258615646249,
        "network_bytes_sent": 104857600,
        "network_bytes_recv": 524288000,
    }
    payload.update(overrides)
    return payload


def test_ingest_metrics_success_persists_and_updates_last_seen(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = ingest_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "PRADNYA-LAPTOP")

    resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {agent_token}"},
        json=_valid_metric_payload(),
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "accepted"
    assert body["machine_id"] == machine_id
    assert isinstance(body["metric_id"], int)
    assert body["alerts_triggered"] == 0
    assert body["alerts_resolved"] == 0

    with session_factory() as db:
        metrics = list(db.scalars(select(Metric)).all())
        assert len(metrics) == 1
        row = metrics[0]
        assert str(row.machine_id) == machine_id
        assert row.cpu_percent == 27.5
        assert row.ram_percent == 62.0
        assert row.ram_total_bytes == 17179869184
        assert row.disk_percent == 49.5
        assert row.network_bytes_sent == 104857600
        assert row.network_bytes_recv == 524288000

        db_machine = db.get(Machine, uuid.UUID(machine_id))
        assert db_machine is not None
        assert db_machine.last_seen_at is not None
        assert db_machine.os_name == "Windows"
        assert db_machine.machine_identifier == "win-guid-laptop-01"

    detail = client.get(
        f"/api/v1/machines/{machine_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "online"
    assert detail.json()["last_seen_at"] is not None


def test_ingest_multiple_metric_submissions(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = ingest_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "MULTI-HOST")

    for cpu_val, sent_bytes in [(15.0, 1000), (22.5, 2500), (31.0, 4000)]:
        resp = client.post(
            "/api/v1/metrics/ingest",
            headers={"Authorization": f"Bearer {agent_token}"},
            json=_valid_metric_payload(
                machine_identifier="multi-guid-01",
                cpu_percent=cpu_val,
                network_bytes_sent=sent_bytes,
            ),
        )
        assert resp.status_code == 202

    with session_factory() as db:
        rows = list(
            db.scalars(
                select(Metric)
                .where(Metric.machine_id == uuid.UUID(machine_id))
                .order_by(Metric.id.asc())
            ).all()
        )
        assert len(rows) == 3
        assert [r.cpu_percent for r in rows] == [15.0, 22.5, 31.0]
        assert [r.network_bytes_sent for r in rows] == [1000, 2500, 4000]


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"cpu_percent": 105.0},
        {"ram_percent": -1.0},
        {"disk_percent": 100.1},
        {"network_bytes_sent": -10},
        {"ram_used_bytes": 20000000000, "ram_total_bytes": 17179869184},
        {"disk_available_bytes": 999999999999, "disk_total_bytes": 512110190592},
        {"recorded_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()},
    ],
)
def test_ingest_invalid_metric_values_rejected(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
    bad_fields: dict[str, object],
) -> None:
    client, session_factory, admin_token = ingest_test_env
    _, agent_token = _register_machine(client, admin_token, "VALIDATION-HOST")

    resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {agent_token}"},
        json=_valid_metric_payload(**bad_fields),
    )
    assert resp.status_code == 422

    with session_factory() as db:
        assert db.scalars(select(Metric)).all() == []


def test_ingest_missing_or_invalid_agent_token_rejected(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = ingest_test_env

    no_auth = client.post("/api/v1/metrics/ingest", json=_valid_metric_payload())
    assert no_auth.status_code == 401
    assert no_auth.json()["error_code"] == "INVALID_AGENT_TOKEN"

    bad_auth = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": "Bearer cp_agt_nonexistent"},
        json=_valid_metric_payload(),
    )
    assert bad_auth.status_code == 401
    assert bad_auth.json()["error_code"] == "INVALID_AGENT_TOKEN"

    admin_jwt_used = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=_valid_metric_payload(),
    )
    assert admin_jwt_used.status_code == 401
    assert admin_jwt_used.json()["error_code"] == "INVALID_AGENT_TOKEN"


def test_ingest_rejects_other_machine_ownership(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = ingest_test_env
    machine_a_id, token_a = _register_machine(
        client,
        admin_token,
        "HOST-A",
        machine_identifier="guid-a",
    )
    machine_b_id, _ = _register_machine(
        client,
        admin_token,
        "HOST-B",
        machine_identifier="guid-b",
    )

    # Attempting to submit with machine_id of another machine.
    wrong_id_resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {token_a}"},
        json=_valid_metric_payload(machine_id=machine_b_id, machine_identifier="guid-a"),
    )
    assert wrong_id_resp.status_code == 403
    assert wrong_id_resp.json()["error_code"] == "MACHINE_OWNERSHIP_MISMATCH"

    # Attempting to submit with machine_identifier of another machine.
    wrong_ident_resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {token_a}"},
        json=_valid_metric_payload(machine_id=machine_a_id, machine_identifier="guid-b"),
    )
    assert wrong_ident_resp.status_code == 409
    assert wrong_ident_resp.json()["error_code"] == "MACHINE_IDENTIFIER_MISMATCH"

    with session_factory() as db:
        assert db.scalars(select(Metric)).all() == []


def test_ingest_rolls_back_machine_updates_on_db_failure(
    ingest_test_env: tuple[TestClient, sessionmaker[Session], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory, admin_token = ingest_test_env
    machine_id, agent_token = _register_machine(client, admin_token, "ROLLBACK-HOST")

    def failing_commit(_self: Session) -> None:
        raise OperationalError("COMMIT", {}, Exception("simulated db failure"))

    monkeypatch.setattr(Session, "commit", failing_commit)

    resp = client.post(
        "/api/v1/metrics/ingest",
        headers={"Authorization": f"Bearer {agent_token}"},
        json=_valid_metric_payload(machine_identifier="rollback-guid"),
    )
    assert resp.status_code == 500
    assert resp.json()["error_code"] == "METRICS_PERSISTENCE_ERROR"

    monkeypatch.undo()

    with session_factory() as db:
        db_machine = db.get(Machine, uuid.UUID(machine_id))
        assert db_machine is not None
        assert db_machine.last_seen_at is None
        assert db_machine.machine_identifier is None
        assert db.scalars(select(Metric)).all() == []
