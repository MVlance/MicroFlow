from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from itertools import count
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from scripts.migrate import apply_migrations
from src.api.dependencies import get_db
from src.api.main import app
from src.config import get_settings
from src.database import create_db_engine, create_session_factory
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

TRUNCATE_SQL = text(
    "TRUNCATE users, projects, experiments, runs, run_params, run_metrics, "
    "registered_models, model_versions RESTART IDENTITY CASCADE"
)


def _assert_test_database(url: str) -> None:
    # guard against accidentally truncating the main database
    db_name = make_url(url).database or ""
    if not db_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run integration tests against non-test database '{db_name}'"
        )


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    url = get_settings().test_database_url
    _assert_test_database(url)
    apply_migrations(url)
    engine = create_db_engine(url, echo=False)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return create_session_factory(test_engine)


@pytest.fixture()
def clean_db(test_engine: Engine) -> None:
    with test_engine.begin() as conn:
        conn.execute(TRUNCATE_SQL)


@pytest.fixture()
def db_session(
    clean_db: None,
    session_factory: sessionmaker[Session],
) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    clean_db: None,
    session_factory: sessionmaker[Session],
) -> Iterator[TestClient]:
    def _override_get_db() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def create_user(db_session: Session) -> Callable[..., User]:
    seq = count(1)

    def _create(
        *,
        username: str | None = None,
        email: str | None = None,
        role: str = "ml_engineer",
        deleted_at: datetime | None = None,
    ) -> User:
        idx = next(seq)
        user = User(
            username=username or f"user_{idx}",
            email=email or f"user_{idx}@mlops.test",
            role=role,
            deleted_at=deleted_at,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _create


@pytest.fixture()
def create_project(
    db_session: Session,
    create_user: Callable[..., User],
) -> Callable[..., Project]:
    seq = count(1)

    def _create(
        *,
        owner: User | None = None,
        name: str | None = None,
        description: str | None = None,
        deleted_at: datetime | None = None,
    ) -> Project:
        idx = next(seq)
        project_owner = owner or create_user()
        project = Project(
            name=name or f"project-{idx}",
            description=description,
            owner_id=project_owner.id,
            deleted_at=deleted_at,
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)
        return project

    return _create


@pytest.fixture()
def create_experiment(
    db_session: Session,
    create_project: Callable[..., Project],
) -> Callable[..., Experiment]:
    seq = count(1)

    def _create(
        *,
        project: Project | None = None,
        name: str | None = None,
        hypothesis: str | None = None,
        created_at: datetime | None = None,
        deleted_at: datetime | None = None,
    ) -> Experiment:
        idx = next(seq)
        parent = project or create_project()
        kwargs: dict[str, Any] = {
            "project_id": parent.id,
            "name": name or f"experiment-{idx}",
            "hypothesis": hypothesis,
            "deleted_at": deleted_at,
        }
        if created_at is not None:
            kwargs["created_at"] = created_at
        experiment = Experiment(**kwargs)
        db_session.add(experiment)
        db_session.commit()
        db_session.refresh(experiment)
        return experiment

    return _create


@pytest.fixture()
def create_run(
    db_session: Session,
    create_experiment: Callable[..., Experiment],
    create_user: Callable[..., User],
) -> Callable[..., Run]:
    seq = count(1)

    def _create(
        *,
        experiment: Experiment | None = None,
        author: User | None = None,
        name: str | None = None,
        status: str = "completed",
        duration_sec: float | None = 120.0,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
        params: dict[str, str] | None = None,
        metrics: list[tuple[str, float, int]] | None = None,
    ) -> Run:
        idx = next(seq)
        exp = experiment or create_experiment()
        run_author = author or create_user()
        start = started_at or datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc) + timedelta(
            minutes=idx * 10
        )
        if status == "running":
            end = None
            dur = None
        else:
            dur = duration_sec
            end = ended_at or (start + timedelta(seconds=dur or 0.0))

        run = Run(
            experiment_id=exp.id,
            author_id=run_author.id,
            name=name or f"run-{idx}",
            status=status,
            duration_sec=dur,
            started_at=start,
            ended_at=end,
        )
        db_session.add(run)
        db_session.flush()

        for key, value in (params or {}).items():
            db_session.add(RunParam(run_id=run.id, param_key=key, param_value=value))
        for metric_key, metric_value, step in metrics or []:
            db_session.add(
                RunMetric(
                    run_id=run.id,
                    metric_key=metric_key,
                    metric_value=metric_value,
                    step=step,
                    recorded_at=end or start,
                )
            )

        db_session.commit()
        db_session.refresh(run)
        return run

    return _create


@pytest.fixture()
def create_registered_model(
    db_session: Session,
    create_project: Callable[..., Project],
) -> Callable[..., RegisteredModel]:
    seq = count(1)

    def _create(
        *,
        project: Project | None = None,
        name: str | None = None,
        description: str | None = None,
    ) -> RegisteredModel:
        idx = next(seq)
        parent = project or create_project()
        model = RegisteredModel(
            project_id=parent.id,
            name=name or f"model-{idx}",
            description=description,
        )
        db_session.add(model)
        db_session.commit()
        db_session.refresh(model)
        return model

    return _create


@pytest.fixture()
def create_model_version(
    db_session: Session,
    create_registered_model: Callable[..., RegisteredModel],
    create_run: Callable[..., Run],
) -> Callable[..., ModelVersion]:
    def _create(
        *,
        registered_model: RegisteredModel | None = None,
        run: Run | None = None,
        version: int = 1,
        stage: str = "none",
        artifact_uri: str | None = None,
    ) -> ModelVersion:
        model = registered_model or create_registered_model()
        linked_run = run or create_run()
        mv = ModelVersion(
            registered_model_id=model.id,
            run_id=linked_run.id,
            version=version,
            stage=stage,
            artifact_uri=artifact_uri or f"s3://ml-artifacts/{model.name}/v{version}/model.bin",
        )
        db_session.add(mv)
        db_session.commit()
        db_session.refresh(mv)
        return mv

    return _create