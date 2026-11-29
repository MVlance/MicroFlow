from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.common import FiniteFloat, NonBlankStr
from src.schemas.model_registry import ModelVersionRead, RegisterModelInput, RunStatus


class RunParamIn(BaseModel):
    param_key: NonBlankStr = Field(max_length=128)
    param_value: str = Field(max_length=512)


class RunMetricIn(BaseModel):
    metric_key: NonBlankStr = Field(max_length=128)
    metric_value: FiniteFloat
    step: int = Field(default=0, ge=0)
    recorded_at: datetime | None = None


class LogCompletedRunRequest(BaseModel):
    experiment_id: int = Field(gt=0)
    author_id: int = Field(gt=0)
    name: NonBlankStr = Field(max_length=128)
    started_at: datetime
    ended_at: datetime
    duration_sec: FiniteFloat | None = Field(default=None, ge=0)
    params: list[RunParamIn] = Field(default_factory=list)
    metrics: list[RunMetricIn] = Field(default_factory=list)
    register_model: RegisterModelInput | None = None

    @model_validator(mode="after")
    def validate_time_bounds(self) -> LogCompletedRunRequest:
        if (self.started_at.tzinfo is None) != (self.ended_at.tzinfo is None):
            raise ValueError("started_at and ended_at must both be timezone-aware or both naive")
        if self.ended_at < self.started_at:
            raise ValueError("ended_at must be greater than or equal to started_at")
        return self


class RunParamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    param_key: str
    param_value: str


class RunMetricRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    metric_key: str
    metric_value: float
    step: int
    recorded_at: datetime


class RunListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    experiment_id: int
    author_id: int
    author_username: str
    name: str
    status: RunStatus
    duration_sec: float | None
    started_at: datetime
    ended_at: datetime | None


class RunDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    experiment_id: int
    author_id: int
    author_username: str
    name: str
    status: RunStatus
    duration_sec: float | None
    started_at: datetime
    ended_at: datetime | None
    params: list[RunParamRead] = Field(default_factory=list)
    metrics: list[RunMetricRead] = Field(default_factory=list)
    model_versions: list[ModelVersionRead] = Field(default_factory=list)
