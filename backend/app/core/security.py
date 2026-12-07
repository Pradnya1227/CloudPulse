import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import bcrypt
import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import APIError
from app.db.session import get_db
from app.models.machine import Machine

AGENT_TOKEN_PREFIX = "cp_agt_"
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AdminPrincipal:
    """Authenticated administrator identity extracted from a verified JWT."""

    username: str
    role: str = "admin"


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password with bcrypt for environment configuration."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def authenticate_admin(username: str, password: str, settings: Settings) -> bool:
    """Validate admin username and password against environment-configured credentials."""
    username_matches = hmac.compare_digest(
        username.encode("utf-8"),
        settings.ADMIN_USERNAME.encode("utf-8"),
    )
    password_matches = verify_password(password, settings.ADMIN_PASSWORD_HASH)
    return username_matches and password_matches


def create_access_token(
    subject: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    now = datetime.now(UTC)
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = now + delta
    expires_in = max(1, int(delta.total_seconds()))

    payload: dict[str, Any] = {
        "sub": subject,
        "role": "admin",
        "type": "access",
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str, settings: Settings) -> AdminPrincipal:
    """Decode and validate an admin JWT access token."""
    auth_headers = {"WWW-Authenticate": "Bearer"}
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
            error_code="TOKEN_EXPIRED",
            headers=auth_headers,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            error_code="INVALID_TOKEN",
            headers=auth_headers,
        ) from exc

    subject = payload.get("sub")
    role = payload.get("role")
    token_type = payload.get("type")

    if (
        not isinstance(subject, str)
        or token_type != "access"
        or role != "admin"
        or not hmac.compare_digest(
            subject.encode("utf-8"),
            settings.ADMIN_USERNAME.encode("utf-8"),
        )
    ):
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token claims.",
            error_code="INVALID_TOKEN",
            headers=auth_headers,
        )

    return AdminPrincipal(username=subject, role="admin")


def get_current_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminPrincipal:
    """FastAPI dependency enforcing valid admin Bearer JWT authentication."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            error_code="MISSING_TOKEN",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_access_token(credentials.credentials, settings)


def require_dashboard_read(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminPrincipal | None:
    """Enforce admin auth for dashboard reads unless PUBLIC_READ_ONLY_DASHBOARD is enabled."""
    if settings.PUBLIC_READ_ONLY_DASHBOARD:
        return None
    return get_current_admin(credentials=credentials, settings=settings)


def hash_agent_token(raw_token: str) -> str:
    """Compute the hex-encoded SHA-256 hash of a raw agent token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_agent_token() -> tuple[str, str, str]:
    """Generate a high-entropy agent token and return (raw_token, prefix, sha256_hash)."""
    raw_token = f"{AGENT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    token_prefix = raw_token[:12]
    token_hash = hash_agent_token(raw_token)
    return raw_token, token_prefix, token_hash


def get_current_agent_machine(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> Machine:
    """FastAPI dependency authenticating a monitoring agent by SHA-256 token hash."""
    auth_headers = {"WWW-Authenticate": "Bearer"}
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
        or not credentials.credentials.startswith(AGENT_TOKEN_PREFIX)
    ):
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive agent token.",
            error_code="INVALID_AGENT_TOKEN",
            headers=auth_headers,
        )

    token_hash = hash_agent_token(credentials.credentials)
    machine = db.scalar(select(Machine).where(Machine.agent_token_hash == token_hash))
    if machine is None or not machine.is_active:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive agent token.",
            error_code="INVALID_AGENT_TOKEN",
            headers=auth_headers,
        )
    return machine
