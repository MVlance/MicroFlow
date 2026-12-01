from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from src.api.dependencies import get_analytics_service
from src.schemas import (
    LeaderboardEntry,
    MetricProgressPoint,
    ProjectPerformanceItem,
)
from src.services import AnalyticsService

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get(
    "/projects/performance",
    response_model=list[ProjectPerformanceItem],
)
def get_projects_performance_summary(
    min_runs: int = Query(default=3, ge=1, le=1000),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[ProjectPerformanceItem]:
    return service.get_projects_performance_summary(min_runs=min_runs)


@router.get(
    "/projects/{project_id}/leaderboard",
    response_model=list[LeaderboardEntry],
)
def get_experiment_leaderboard(
    project_id: int = Path(..., gt=0),
    metric_key: str = Query(..., min_length=1),
    higher_is_better: bool = Query(default=True),
    top_n: int = Query(default=3, ge=1, le=100),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[LeaderboardEntry]:
    return service.get_experiment_leaderboard(
        project_id,
        metric_key,
        higher_is_better=higher_is_better,
        top_n=top_n,
    )


@router.get(
    "/experiments/{experiment_id}/progress",
    response_model=list[MetricProgressPoint],
)
def get_metric_progress(
    experiment_id: int = Path(..., gt=0),
    metric_key: str = Query(..., min_length=1),
    service: AnalyticsService = Depends(get_analytics_service),
) -> list[MetricProgressPoint]:
    return service.get_metric_progress(experiment_id, metric_key)
