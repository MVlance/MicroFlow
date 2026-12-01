from __future__ import annotations

from sqlalchemy.orm import Session

from src.exceptions import (
    DomainValidationError,
    ExperimentNotFoundError,
    ProjectNotFoundError,
)
from src.repositories import AnalyticsRepository, ExperimentRepository, ProjectRepository
from src.schemas import (
    LeaderboardEntry,
    MetricProgressPoint,
    ProjectPerformanceItem,
)


class AnalyticsService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.projects = ProjectRepository(session)
        self.experiments = ExperimentRepository(session)
        self.analytics = AnalyticsRepository(session)

    def get_experiment_leaderboard(
        self,
        project_id: int,
        metric_key: str,
        *,
        higher_is_better: bool = True,
        top_n: int = 3,
    ) -> list[LeaderboardEntry]:
        key = metric_key.strip()
        if not key:
            raise DomainValidationError("metric_key must not be empty")
        if top_n < 1:
            raise DomainValidationError("top_n must be at least 1", details={"top_n": top_n})

        if self.projects.get_by_id(project_id) is None:
            raise ProjectNotFoundError(
                f"Active project {project_id} not found",
                details={"project_id": project_id},
            )

        rows = self.analytics.get_experiment_leaderboard(
            project_id,
            key,
            higher_is_better=higher_is_better,
            top_n=top_n,
        )
        return [LeaderboardEntry.model_validate(row) for row in rows]

    def get_metric_progress(
        self,
        experiment_id: int,
        metric_key: str,
    ) -> list[MetricProgressPoint]:
        key = metric_key.strip()
        if not key:
            raise DomainValidationError("metric_key must not be empty")

        if self.experiments.get_by_id(experiment_id) is None:
            raise ExperimentNotFoundError(
                f"Active experiment {experiment_id} not found",
                details={"experiment_id": experiment_id},
            )

        rows = self.analytics.get_metric_progress(experiment_id, key)
        return [MetricProgressPoint.model_validate(row) for row in rows]

    def get_projects_performance_summary(
        self,
        *,
        min_runs: int = 3,
    ) -> list[ProjectPerformanceItem]:
        if min_runs < 1:
            raise DomainValidationError("min_runs must be at least 1", details={"min_runs": min_runs})

        rows = self.analytics.get_projects_performance_summary(min_runs=min_runs)
        return [ProjectPerformanceItem.model_validate(row) for row in rows]