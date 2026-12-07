import hashlib
import uuid
from collections.abc import Generator
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, get_current_agent_machine, hash_password
from app.db.session import get_db
from app.main import create_app
from app.models.machine import Machine


@compiles(PG_UUID, "sqlite")
def _compile_pg_uuid_for_sqlite(_type: PG_UUID, _compiler: object, **_kw: object) -> str:
    return "CHAR(36)"


@pytest.fixture(scope="module")
def admin_password_hash() -> str:
    """Compute one bcrypt hash per module so tests stay fast."""
    return hash_password("Module2AdminPass!2026")


@pytest.fixture
def machine_test_env(
    monkeypatch: pytest.MonkeyPatch,
    admin_password_hash: str,
) -> Generator[tuple[TestClient, sessionmaker[Session], str], None, None]:
    """Provide an isolated in-memory SQLite DB, TestClient, and valid admin JWT."""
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
    # Strip PostgreSQL-specific gen_random_uuid() server default for SQLite DDL only.
    machines_table.c.id.server_default = None
    test_metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )

    app = create_app()

    # Mount a test-only probe route to verify the reusable agent auth dependency.
    @app.get("/_test/agent-whoami")
    def agent_whoami(
        machine: Annotated[Machine, Depends(get_current_agent_machine)],
    ) -> dict[str, str]:
        return {"machine_id": str(machine.id), "hostname": machine.hostname}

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


def test_register_machine_success_and_never_stores_plaintext_token(
    machine_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, session_factory, admin_token = machine_test_env
    response = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "Pradnya Windows Laptop",
            "hostname": "PRADNYA-LAPTOP",
            "operating_system": "Windows",
            "description": "Primary developer workstation",
            "machine_identifier": "win-guid-001",
        },
    )
    assert response.status_code == 201
    body = response.json()

    raw_token = body["agent_token"]
    assert raw_token.startswith("cp_agt_")
    assert body["warning"] == "Store this token securely. It will not be shown again."

    machine = body["machine"]
    assert uuid.UUID(machine["id"])
    assert machine["hostname"] == "PRADNYA-LAPTOP"
    assert machine["display_name"] == "Pradnya Windows Laptop"
    assert machine["os_name"] == "Windows"
    assert machine["description"] == "Primary developer workstation"
    assert machine["machine_identifier"] == "win-guid-001"
    assert machine["status"] == "never_reported"
    assert machine["agent_token_prefix"] == raw_token[:12]
    assert machine["is_active"] is True
    assert machine["last_seen_at"] is None
    assert "agent_token_hash" not in machine

    with session_factory() as db:
        db_machine = db.get(Machine, uuid.UUID(machine["id"]))
        assert db_machine is not None
        assert db_machine.agent_token_hash != raw_token
        assert len(db_machine.agent_token_hash) == 64
        expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        assert db_machine.agent_token_hash == expected_hash


def test_duplicate_machine_registration_rejected(
    machine_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = machine_test_env
    payload = {
        "hostname": "DUP-HOST",
        "machine_identifier": "dup-guid-123",
    }
    first = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=payload,
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json=payload,
    )
    assert second.status_code == 409
    assert second.json()["error_code"] == "DUPLICATE_MACHINE"


def test_list_and_get_individual_machine(
    machine_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = machine_test_env
    reg = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "display_name": "Ubuntu Build Node",
            "hostname": "build-01",
            "os_name": "Linux",
            "description": "CI runner",
        },
    )
    assert reg.status_code == 201
    machine_id = reg.json()["machine"]["id"]

    list_resp = client.get(
        "/api/v1/machines",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert list_resp.status_code == 200
    list_body = list_resp.json()
    assert list_body["total"] == 1
    assert list_body["items"][0]["id"] == machine_id
    assert list_body["items"][0]["status"] == "never_reported"
    assert "agent_token_hash" not in list_body["items"][0]
    assert "agent_token" not in list_body["items"][0]

    detail_resp = client.get(
        f"/api/v1/machines/{machine_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert detail_resp.status_code == 200
    assert detail_resp.json()["hostname"] == "build-01"
    assert detail_resp.json()["description"] == "CI runner"

    missing_resp = client.get(
        f"/api/v1/machines/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error_code"] == "MACHINE_NOT_FOUND"


def test_admin_auth_required_for_registration_and_listing(
    machine_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, _ = machine_test_env

    reg_unauth = client.post("/api/v1/machines/register", json={"hostname": "unauth-host"})
    assert reg_unauth.status_code == 401
    assert reg_unauth.json()["error_code"] == "MISSING_TOKEN"

    list_unauth = client.get("/api/v1/machines")
    assert list_unauth.status_code == 401
    assert list_unauth.json()["error_code"] == "MISSING_TOKEN"

    detail_unauth = client.get(f"/api/v1/machines/{uuid.uuid4()}")
    assert detail_unauth.status_code == 401
    assert detail_unauth.json()["error_code"] == "MISSING_TOKEN"


def test_agent_token_authentication_rotation_and_revocation(
    machine_test_env: tuple[TestClient, sessionmaker[Session], str],
) -> None:
    client, _, admin_token = machine_test_env
    reg = client.post(
        "/api/v1/machines/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"hostname": "agent-host"},
    )
    assert reg.status_code == 201
    machine_id = reg.json()["machine"]["id"]
    first_token = reg.json()["agent_token"]

    # Valid agent token authenticates cleanly.
    ok_resp = client.get(
        "/_test/agent-whoami",
        headers={"Authorization": f"Bearer {first_token}"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"machine_id": machine_id, "hostname": "agent-host"}

    # Invalid / malformed token rejected.
    bad_resp = client.get(
        "/_test/agent-whoami",
        headers={"Authorization": "Bearer cp_agt_invalid_token_value"},
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error_code"] == "INVALID_AGENT_TOKEN"

    # Rotate token: new token works, old token is immediately revoked.
    rotate_resp = client.post(
        f"/api/v1/machines/{machine_id}/rotate-token",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert rotate_resp.status_code == 200
    second_token = rotate_resp.json()["agent_token"]
    assert second_token.startswith("cp_agt_")
    assert second_token != first_token

    old_rejected = client.get(
        "/_test/agent-whoami",
        headers={"Authorization": f"Bearer {first_token}"},
    )
    assert old_rejected.status_code == 401
    assert old_rejected.json()["error_code"] == "INVALID_AGENT_TOKEN"

    new_accepted = client.get(
        "/_test/agent-whoami",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert new_accepted.status_code == 200

    # Disable/revoke machine via PATCH is_active=false: active token is rejected.
    revoke_resp = client.patch(
        f"/api/v1/machines/{machine_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["is_active"] is False

    revoked_rejected = client.get(
        "/_test/agent-whoami",
        headers={"Authorization": f"Bearer {second_token}"},
    )
    assert revoked_rejected.status_code == 401
    assert revoked_rejected.json()["error_code"] == "INVALID_AGENT_TOKEN"
