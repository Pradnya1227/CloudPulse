import logging
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.exceptions import APIError
from app.core.security import (
    AdminPrincipal,
    authenticate_admin,
    create_access_token,
    get_current_admin,
)
from app.schemas.auth import AdminLoginRequest, AdminUserResponse, TokenResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login_admin(
    payload: AdminLoginRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Authenticate the configured administrator and issue a JWT access token."""
    if not authenticate_admin(payload.username, payload.password, settings):
        logger.warning("Failed admin login attempt for username=%r", payload.username)
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            error_code="INVALID_CREDENTIALS",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token, expires_in = create_access_token(
        subject=settings.ADMIN_USERNAME,
        settings=settings,
    )
    logger.info("Admin login succeeded for username=%r", settings.ADMIN_USERNAME)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.get("/me", response_model=AdminUserResponse, status_code=status.HTTP_200_OK)
def get_admin_me(
    current_admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
) -> AdminUserResponse:
    """Verify the caller's admin JWT and return the active admin identity."""
    return AdminUserResponse(username=current_admin.username, role="admin")
