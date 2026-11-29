from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LeaderboardEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    experiment_id: int
    experiment_name: str
    run_id: int
    run_name: str
    author_username: str
    metric_key: str
    best_metric_value: float
    rank_in_experiment: int


class MetricProgressPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: int
    run_name: str
    started_at: datetime
    final_step: int
    metric_value: float
    previous_value: float | None
    delta_from_prev: float | None
    rolling_avg_3: float


class ProjectPerformanceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    project_name: str
    owner_username: str
    total_runs: int
    completed_runs: int
    failed_runs: int
    success_rate_pct: float
    total_duration_sec: float
    avg_duration_sec: float
    prod_models_count: int
    total_model_versions: int
