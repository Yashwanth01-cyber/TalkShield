"""Pydantic schemas for user registration, login, and profile responses."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.security import validate_password_strength


class UserRegisterRequest(BaseModel):
    """Request payload for creating a new user account."""

    email: EmailStr
    password: str = Field(..., min_length=10, max_length=128)

    @model_validator(mode="after")
    def _check_password_policy(self) -> "UserRegisterRequest":
        validate_password_strength(self.password, email=str(self.email))
        return self


class UserLoginRequest(BaseModel):
    """Request payload for obtaining a JWT access token."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    """Safe user profile response (never includes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(..., ge=1)
