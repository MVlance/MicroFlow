from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.common import NonBlankStr

ModelStage = Literal["none", "staging", "production", "archived"]
RunStatus = Literal["running", "completed", "failed", "killed"]


class RegisterModelInput(BaseModel):
    name: NonBlankStr = Field(max_length=128)
    description: str | None = None
    artifact_uri: NonBlankStr = Field(max_length=1024)


class PromoteStageRequest(BaseModel):
    target_stage: ModelStage


class ModelVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    registered_model_id: int
    run_id: int
    version: int
    stage: ModelStage
    artifact_uri: str
    created_at: datetime
    updated_at: datetime


class PromoteStageResponse(BaseModel):
    version: ModelVersionRead
    archived_previous_version_id: int | None = None


class ProjectModelSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    description: str | None
    created_at: datetime
    production_version_id: int | None = None
    production_version: int | None = None
    production_artifact_uri: str | None = None
    production_run_id: int | None = None
    production_run_name: str | None = None
    production_run_status: RunStatus | None = None
