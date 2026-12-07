from typing import Literal

from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    """Credentials payload for single-admin authentication."""

    username: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=256)


class TokenResponse(BaseModel):
    """JWT access token response returned after successful admin login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class AdminUserResponse(BaseModel):
    """Authenticated administrator profile response."""

    username: str
    role: Literal["admin"] = "admin"
