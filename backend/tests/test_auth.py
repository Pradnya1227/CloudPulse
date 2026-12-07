from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.main import create_app


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, str]:
    """Provide a TestClient configured with a fresh bcrypt-hashed admin password."""
    test_password = "StrongTestPassword!2026"
    password_hash = hash_password(test_password)

    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", password_hash)
    monkeypatch.setenv(
        "SECRET_KEY",
        "test_only_jwt_signing_key_with_sufficient_entropy_0123456789abcdef",
    )
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")

    get_settings.cache_clear()
    app = create_app()
    yield TestClient(app), test_password
    get_settings.cache_clear()


def test_admin_login_success(auth_client: tuple[TestClient, str]) -> None:
    client, password = auth_client
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": password},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 3600
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 20


def test_admin_login_invalid_password(auth_client: tuple[TestClient, str]) -> None:
    client, _ = auth_client
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong-password"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["error_code"] == "INVALID_CREDENTIALS"
    assert "timestamp" in data


def test_admin_login_invalid_username(auth_client: tuple[TestClient, str]) -> None:
    client, password = auth_client
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "not_admin", "password": password},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


def test_protected_me_with_valid_token(auth_client: tuple[TestClient, str]) -> None:
    client, password = auth_client
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": password},
    )
    token = login_resp.json()["access_token"]

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json() == {"username": "admin", "role": "admin"}


def test_protected_me_missing_token(auth_client: tuple[TestClient, str]) -> None:
    client, _ = auth_client
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.json()["error_code"] == "MISSING_TOKEN"


def test_protected_me_invalid_token(auth_client: tuple[TestClient, str]) -> None:
    client, _ = auth_client
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_TOKEN"


def test_protected_me_expired_token(auth_client: tuple[TestClient, str]) -> None:
    client, _ = auth_client
    settings = get_settings()
    expired_token, _ = create_access_token(
        subject=settings.ADMIN_USERNAME,
        settings=settings,
        expires_delta=timedelta(seconds=-10),
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


def test_protected_me_rejects_non_admin_claims(auth_client: tuple[TestClient, str]) -> None:
    client, _ = auth_client
    settings = get_settings()
    forged_token = jwt.encode(
        {
            "sub": settings.ADMIN_USERNAME,
            "role": "viewer",
            "type": "access",
            "iat": 1700000000,
            "exp": 9999999999,
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {forged_token}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_TOKEN"
