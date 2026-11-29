from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.schemas.common import NonBlankStr

UserRole = Literal["admin", "ml_engineer", "viewer"]


class UserCreate(BaseModel):
    username: NonBlankStr = Field(max_length=64)
    email: NonBlankStr = Field(max_length=255)
    role: UserRole = "ml_engineer"

    @field_validator("email")
    @classmethod
    def validate_email_shape(cls, value: str) -> str:
        local, sep, domain = value.partition("@")
        if not sep or not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("email must contain a valid local part and domain")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: UserRole
    created_at: datetime
