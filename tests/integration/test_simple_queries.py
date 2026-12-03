from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from src.exceptions import (
    DomainValidationError,
    ExperimentNotFoundError,
    ProjectNotFoundError,
)
from src.models import Experiment, ModelVersion, Project, RegisteredModel, Run, User
from src.services import ExperimentService, ModelRegistryService, RunService


def test_list_project_experiments_filters_searches_sorts_and_paginates(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
) -> None:
    owner = create_user(username="dmytro.k", email="dmytro@mlops.test")
    project = create_project(owner=owner, name="fraud-scoring")
    base = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)

    create_experiment(
        project=project,
        name="alpha-lag-v1",
        hypothesis="Merchant velocity lags improve recall",
        created_at=base,
    )
    create_experiment(
        project=project,
        name="beta-weights",
        hypothesis="Focal loss tuning",
        created_at=base + timedelta(days=2),
    )
    create_experiment(
        project=project,
        name="gamma-tree",
        hypothesis="Adding 30d LAG features helps night traffic",
        created_at=base + timedelta(days=4),
    )
    create_experiment(
        project=project,
        name="deleted-lag-exp",
        hypothesis="Should stay hidden",
        created_at=base + timedelta(days=5),
        deleted_at=base + timedelta(days=6),
    )

    service = ExperimentService(db_session)

    search_page = service.list_project_experiments(
        project.id,
        search="LAG",
        sort_by="name",
        sort_order="asc",
        limit=10,
        offset=0,
    )
    assert search_page.total == 2
    assert [e.name for e in search_page.items] == ["alpha-lag-v1", "gamma-tree"]
    assert all(e.owner_id == owner.id and e.owner_username == "dmytro.k" for e in search_page.items)

    after_page = service.list_project_experiments(
        project.id,
        created_after=base + timedelta(days=1),
        sort_by="created_at",
        sort_order="desc",
        limit=1,
        offset=1,
    )
    assert after_page.total == 2
    assert len(after_page.items) == 1
    assert after_page.items[0].name == "beta-weights"

    with pytest.raises(DomainValidationError):
        service.list_project_experiments(project.id, sort_by="invalid_col")

    with pytest.raises(ProjectNotFoundError):
        service.list_project_experiments(999999)


def test_list_experiment_runs_filters_by_status_duration_sorts_and_paginates(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
) -> None:
    author = create_user(username="taras.m", email="taras@mlops.test")
    project = create_project(owner=author)
    exp = create_experiment(project=project)
    base = datetime(2026, 10, 5, 8, 0, 0, tzinfo=timezone.utc)

    create_run(experiment=exp, author=author, name="r-fast", status="completed", duration_sec=100.0, started_at=base)
    create_run(experiment=exp, author=author, name="r-mid", status="completed", duration_sec=350.0, started_at=base + timedelta(hours=1))
    create_run(experiment=exp, author=author, name="r-slow", status="completed", duration_sec=700.0, started_at=base + timedelta(hours=2))
    create_run(experiment=exp, author=author, name="r-fail", status="failed", duration_sec=300.0, started_at=base + timedelta(hours=3))
    create_run(experiment=exp, author=author, name="r-live", status="running", started_at=base + timedelta(hours=4))

    service = RunService(db_session)

    filtered = service.list_experiment_runs(
        exp.id,
        status="completed",
        min_duration_sec=200.0,
        max_duration_sec=800.0,
        sort_by="duration_sec",
        sort_order="desc",
        limit=1,
        offset=0,
    )
    assert filtered.total == 2
    assert len(filtered.items) == 1
    assert filtered.items[0].name == "r-slow"
    assert filtered.items[0].author_username == "taras.m"

    page2 = service.list_experiment_runs(
        exp.id,
        status="completed",
        min_duration_sec=200.0,
        max_duration_sec=800.0,
        sort_by="duration_sec",
        sort_order="desc",
        limit=1,
        offset=1,
    )
    assert page2.items[0].name == "r-mid"

    with pytest.raises(DomainValidationError):
        service.list_experiment_runs(exp.id, min_duration_sec=500.0, max_duration_sec=100.0)

    with pytest.raises(ExperimentNotFoundError):
        service.list_experiment_runs(999999)


def test_list_project_models_left_joins_production_version_only(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    user = create_user()
    project = create_project(owner=user)
    exp = create_experiment(project=project)

    run_v1 = create_run(experiment=exp, author=user, name="prod-run-v1")
    run_v2 = create_run(experiment=exp, author=user, name="staging-run-v2")
    run_shadow = create_run(experiment=exp, author=user, name="shadow-run")

    model_prod = create_registered_model(project=project, name="alpha-scorer", description="EU card scorer")
    model_no_prod = create_registered_model(project=project, name="beta-shadow", description="Shadow candidate")

    create_model_version(registered_model=model_prod, run=run_v1, version=1, stage="archived")
    mv_prod = create_model_version(registered_model=model_prod, run=run_v1, version=2, stage="production")
    create_model_version(registered_model=model_prod, run=run_v2, version=3, stage="staging")
    create_model_version(registered_model=model_no_prod, run=run_shadow, version=1, stage="staging")

    service = ModelRegistryService(db_session)

    page = service.list_project_models(project.id, sort_by="name", sort_order="asc")
    assert page.total == 2
    assert [m.name for m in page.items] == ["alpha-scorer", "beta-shadow"]

    first, second = page.items
    assert first.production_version_id == mv_prod.id
    assert first.production_version == 2
    assert first.production_run_id == run_v1.id
    assert first.production_run_name == "prod-run-v1"
    assert first.production_run_status == "completed"

    assert second.production_version_id is None
    assert second.production_version is None
    assert second.production_run_id is None
    assert second.production_artifact_uri is None

    searched = service.list_project_models(project.id, search="shadow")
    assert searched.total == 1
    assert searched.items[0].name == "beta-shadow"

    with pytest.raises(ProjectNotFoundError):
        service.list_project_models(999999)
