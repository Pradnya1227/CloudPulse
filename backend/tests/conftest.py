import os

import pytest
from fastapi.testclient import TestClient

# Populate ephemeral test-only configuration before importing application modules.
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://cloudpulse:test_only_placeholder@localhost:5432/cloudpulse",
)
os.environ.setdefault(
    "SECRET_KEY",
    "test_only_ephemeral_secret_key_not_for_production_0123456789abcdef",
)
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD_HASH", "test_only_hash_placeholder")

from app.core.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient with fresh cached settings."""
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)
