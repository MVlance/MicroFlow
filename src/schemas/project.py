from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.common import NonBlankStr


class ProjectCreate(BaseModel):
    name: NonBlankStr = Field(max_length=128)
    description: str | None = None
    owner_id: int = Field(gt=0)


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    owner_id: int
    created_at: datetime
