from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from src.exceptions import (
    DuplicateEntityError,
    ExperimentNotFoundError,
    ProjectNotFoundError,
    RunLinkedToModelError,
    RunNotFoundError,
)
from src.models import (
    Experiment,
    ModelVersion,
    Project,
    RegisteredModel,
    Run,
    RunMetric,
    RunParam,
    User,
)
from src.schemas import ExperimentCreate, ProjectCreate
from src.services import ExperimentService, ProjectService, RunService


def test_soft_delete_experiment_hides_it_and_allows_name_reuse(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
) -> None:
    user = create_user()
    project = create_project(owner=user)
    exp = create_experiment(project=project, name="lgbm-baseline")
    run = create_run(experiment=exp, author=user)

    exp_service = ExperimentService(db_session)
    run_service = RunService(db_session)

    with pytest.raises(DuplicateEntityError):
        exp_service.create_experiment(project.id, ExperimentCreate(name="lgbm-baseline"))

    exp_service.soft_delete_experiment(exp.id)

    db_session.expire_all()
    raw_exp = db_session.get(Experiment, exp.id)
    assert raw_exp is not None and raw_exp.deleted_at is not None

    page = exp_service.list_project_experiments(project.id)
    assert page.total == 0
    assert page.items == []

    with pytest.raises(RunNotFoundError):
        run_service.get_run_detail(run.id)

    with pytest.raises(ExperimentNotFoundError):
        exp_service.soft_delete_experiment(exp.id)

    recreated = exp_service.create_experiment(project.id, ExperimentCreate(name="lgbm-baseline"))
    assert recreated.id != exp.id
    assert recreated.name == "lgbm-baseline"


def test_soft_delete_project_cascades_deleted_at_to_experiments_and_allows_name_reuse(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
) -> None:
    user = create_user()
    project = create_project(owner=user, name="fraud-scoring")
    exp1 = create_experiment(project=project, name="exp-a")
    exp2 = create_experiment(project=project, name="exp-b")

    project_service = ProjectService(db_session)
    exp_service = ExperimentService(db_session)

    with pytest.raises(DuplicateEntityError):
        project_service.create_project(ProjectCreate(name="fraud-scoring", owner_id=user.id))

    project_service.soft_delete_project(project.id)

    db_session.expire_all()
    raw_project = db_session.get(Project, project.id)
    raw_exp1 = db_session.get(Experiment, exp1.id)
    raw_exp2 = db_session.get(Experiment, exp2.id)
    assert raw_project is not None and raw_project.deleted_at is not None
    assert raw_exp1 is not None and raw_exp1.deleted_at is not None
    assert raw_exp2 is not None and raw_exp2.deleted_at is not None

    assert project_service.list_projects().total == 0

    with pytest.raises(ProjectNotFoundError):
        exp_service.list_project_experiments(project.id)

    with pytest.raises(ProjectNotFoundError):
        project_service.soft_delete_project(project.id)

    recreated = project_service.create_project(ProjectCreate(name="fraud-scoring", owner_id=user.id))
    assert recreated.id != project.id
    assert recreated.name == "fraud-scoring"


def test_hard_delete_unlinked_run_cascades_params_and_metrics(
    db_session: Session,
    session_factory: sessionmaker[Session],
    create_run: Callable[..., Run],
) -> None:
    run = create_run(
        params={"lr": "0.05", "depth": "6"},
        metrics=[("pr_auc", 0.85, 1), ("pr_auc", 0.88, 2)],
    )
    service = RunService(db_session)

    service.hard_delete_run(run.id)

    with session_factory() as verify_session:
        assert verify_session.get(Run, run.id) is None
        assert (
            verify_session.scalar(select(func.count(RunParam.id)).where(RunParam.run_id == run.id))
            == 0
        )
        assert (
            verify_session.scalar(select(func.count(RunMetric.id)).where(RunMetric.run_id == run.id))
            == 0
        )

    with pytest.raises(RunNotFoundError):
        service.hard_delete_run(run.id)


def test_hard_delete_run_linked_to_model_version_raises_conflict_and_preserves_data(
    db_session: Session,
    session_factory: sessionmaker[Session],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    run = create_run(
        params={"lr": "0.03"},
        metrics=[("pr_auc", 0.91, 1)],
    )
    model = create_registered_model(name="protected-model")
    mv = create_model_version(registered_model=model, run=run, version=1, stage="production")

    with pytest.raises(RunLinkedToModelError) as exc_info:
        RunService(db_session).hard_delete_run(run.id)

    assert exc_info.value.http_status == 409
    assert exc_info.value.details == {"run_id": run.id}

    with session_factory() as verify_session:
        assert verify_session.get(Run, run.id) is not None
        assert verify_session.get(ModelVersion, mv.id) is not None
        assert (
            verify_session.scalar(select(func.count(RunParam.id)).where(RunParam.run_id == run.id))
            == 1
        )
        assert (
            verify_session.scalar(select(func.count(RunMetric.id)).where(RunMetric.run_id == run.id))
            == 1
        )
