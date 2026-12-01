from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends
from sqlalchemy.orm import Session

from src.database import get_session
from src.services import (
    AnalyticsService,
    ExperimentService,
    ModelRegistryService,
    ProjectService,
    RunService,
    UserService,
)


def get_db() -> Iterator[Session]:
    yield from get_session()


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


def get_project_service(db: Session = Depends(get_db)) -> ProjectService:
    return ProjectService(db)


def get_experiment_service(db: Session = Depends(get_db)) -> ExperimentService:
    return ExperimentService(db)


def get_run_service(db: Session = Depends(get_db)) -> RunService:
    return RunService(db)


def get_model_registry_service(db: Session = Depends(get_db)) -> ModelRegistryService:
    return ModelRegistryService(db)


def get_analytics_service(db: Session = Depends(get_db)) -> AnalyticsService:
    return AnalyticsService(db)
