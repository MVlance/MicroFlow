from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.common import NonBlankStr


class ExperimentCreate(BaseModel):
    name: NonBlankStr = Field(max_length=128)
    hypothesis: str | None = None


class ExperimentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    hypothesis: str | None
    created_at: datetime


class ExperimentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    hypothesis: str | None
    created_at: datetime
    owner_id: int
    owner_username: str
