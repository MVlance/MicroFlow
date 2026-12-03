from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from src.exceptions import (
    ExperimentNotFoundError,
    InactiveEntityError,
    InvalidMetricValueError,
    InvalidParamError,
    UserNotFoundError,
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
from src.repositories import ModelRegistryRepository, RunRepository
from src.schemas import (
    LogCompletedRunRequest,
    RegisterModelInput,
    RunMetricIn,
    RunParamIn,
)
from src.services import RunService


def _build_payload(
    experiment_id: int,
    author_id: int,
    *,
    name: str = "lgbm-run-1",
    register_model: RegisterModelInput | None = None,
) -> LogCompletedRunRequest:
    started = datetime(2026, 10, 10, 12, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=185.5)
    return LogCompletedRunRequest(
        experiment_id=experiment_id,
        author_id=author_id,
        name=name,
        started_at=started,
        ended_at=ended,
        params=[
            RunParamIn(param_key="max_depth", param_value="7"),
            RunParamIn(param_key="learning_rate", param_value="0.03"),
        ],
        metrics=[
            RunMetricIn(metric_key="pr_auc", metric_value=0.84, step=1),
            RunMetricIn(metric_key="pr_auc", metric_value=0.88, step=2),
            RunMetricIn(metric_key="val_loss", metric_value=0.12, step=2),
        ],
        register_model=register_model,
    )


def test_log_completed_run_creates_run_params_metrics_and_increments_model_version(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user(username="olena.s", email="olena@mlops.test")
    project = create_project(owner=author, name="card-fraud")
    experiment = create_experiment(project=project, name="lgbm-lags")
    service = RunService(db_session)

    first = service.log_completed_run(
        _build_payload(
            experiment.id,
            author.id,
            name="lgbm-v1",
            register_model=RegisterModelInput(
                name="fraud-scorer",
                description="Primary scorer",
                artifact_uri="s3://ml/fraud/v1/model.txt",
            ),
        )
    )

    assert first.status == "completed"
    assert first.duration_sec == pytest.approx(185.5)
    assert first.author_username == "olena.s"
    assert [(p.param_key, p.param_value) for p in first.params] == [
        ("learning_rate", "0.03"),
        ("max_depth", "7"),
    ]
    assert [(m.metric_key, m.step, m.metric_value) for m in first.metrics] == [
        ("pr_auc", 1, 0.84),
        ("pr_auc", 2, 0.88),
        ("val_loss", 2, 0.12),
    ]
    assert len(first.model_versions) == 1
    assert first.model_versions[0].version == 1
    assert first.model_versions[0].stage == "none"

    second = service.log_completed_run(
        _build_payload(
            experiment.id,
            author.id,
            name="lgbm-v2",
            register_model=RegisterModelInput(
                name="fraud-scorer",
                artifact_uri="s3://ml/fraud/v2/model.txt",
            ),
        )
    )

    assert len(second.model_versions) == 1
    assert second.model_versions[0].registered_model_id == first.model_versions[0].registered_model_id
    assert second.model_versions[0].version == 2
    assert second.model_versions[0].stage == "none"


def test_log_completed_run_without_model_registration(
    db_session: Session,
    create_user: Callable[..., User],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user()
    experiment = create_experiment()
    service = RunService(db_session)

    result = service.log_completed_run(_build_payload(experiment.id, author.id))

    assert result.id > 0
    assert result.model_versions == []
    fetched = service.get_run_detail(result.id)
    assert fetched.id == result.id
    assert len(fetched.params) == 2
    assert len(fetched.metrics) == 3


def test_log_completed_run_rejects_missing_or_inactive_entities(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
) -> None:
    now = datetime.now(timezone.utc)
    active_user = create_user()
    deleted_user = create_user(deleted_at=now)
    active_project = create_project(owner=active_user)
    deleted_project = create_project(owner=active_user, deleted_at=now)
    active_exp = create_experiment(project=active_project)
    deleted_exp = create_experiment(project=active_project, deleted_at=now)
    exp_in_deleted_project = create_experiment(project=deleted_project)

    service = RunService(db_session)

    with pytest.raises(ExperimentNotFoundError):
        service.log_completed_run(_build_payload(999999, active_user.id))

    with pytest.raises(InactiveEntityError):
        service.log_completed_run(_build_payload(deleted_exp.id, active_user.id))

    with pytest.raises(InactiveEntityError):
        service.log_completed_run(_build_payload(exp_in_deleted_project.id, active_user.id))

    with pytest.raises(UserNotFoundError):
        service.log_completed_run(_build_payload(active_exp.id, 999999))

    with pytest.raises(InactiveEntityError):
        service.log_completed_run(_build_payload(active_exp.id, deleted_user.id))


def test_log_completed_run_rejects_duplicate_params_and_metrics(
    db_session: Session,
    create_user: Callable[..., User],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user()
    experiment = create_experiment()
    started = datetime(2026, 10, 10, 12, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=60)
    service = RunService(db_session)

    with pytest.raises(InvalidParamError):
        service.log_completed_run(
            LogCompletedRunRequest(
                experiment_id=experiment.id,
                author_id=author.id,
                name="dup-params",
                started_at=started,
                ended_at=ended,
                params=[
                    RunParamIn(param_key="lr", param_value="0.01"),
                    RunParamIn(param_key="lr", param_value="0.02"),
                ],
            )
        )

    with pytest.raises(InvalidMetricValueError):
        service.log_completed_run(
            LogCompletedRunRequest(
                experiment_id=experiment.id,
                author_id=author.id,
                name="dup-metrics",
                started_at=started,
                ended_at=ended,
                metrics=[
                    RunMetricIn(metric_key="pr_auc", metric_value=0.8, step=1),
                    RunMetricIn(metric_key="pr_auc", metric_value=0.85, step=1),
                ],
            )
        )


def test_log_completed_run_rolls_back_all_tables_on_mid_transaction_metrics_failure(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    create_user: Callable[..., User],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user()
    experiment = create_experiment()

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated metric insert failure")

    monkeypatch.setattr(RunRepository, "bulk_insert_metrics", _boom)

    payload = _build_payload(
        experiment.id,
        author.id,
        register_model=RegisterModelInput(
            name="rollback-model",
            artifact_uri="s3://ml/rollback/model.bin",
        ),
    )

    with pytest.raises(RuntimeError, match="simulated metric insert failure"):
        RunService(db_session).log_completed_run(payload)

    with session_factory() as verify_session:
        for model_cls in (Run, RunParam, RunMetric, RegisteredModel, ModelVersion):
            count_rows = verify_session.scalar(select(func.count()).select_from(model_cls))
            assert count_rows == 0


def test_log_completed_run_rolls_back_registered_model_on_version_failure(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    create_user: Callable[..., User],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user()
    experiment = create_experiment()

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated version insert failure")

    monkeypatch.setattr(ModelRegistryRepository, "create_version", _boom)

    payload = _build_payload(
        experiment.id,
        author.id,
        register_model=RegisterModelInput(
            name="orphan-check-model",
            artifact_uri="s3://ml/orphan/model.bin",
        ),
    )

    with pytest.raises(RuntimeError, match="simulated version insert failure"):
        RunService(db_session).log_completed_run(payload)

    with session_factory() as verify_session:
        for model_cls in (Run, RunParam, RunMetric, RegisteredModel, ModelVersion):
            count_rows = verify_session.scalar(select(func.count()).select_from(model_cls))
            assert count_rows == 0


def test_log_completed_run_concurrent_first_model_registration_assigns_unique_versions(
    session_factory: sessionmaker[Session],
    create_user: Callable[..., User],
    create_experiment: Callable[..., Experiment],
) -> None:
    author = create_user()
    experiment = create_experiment()
    # barrier aligns both threads so they race on INSERT ... ON CONFLICT + FOR UPDATE together
    barrier = Barrier(2)

    def _worker(run_name: str) -> int:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            detail = RunService(session).log_completed_run(
                _build_payload(
                    experiment.id,
                    author.id,
                    name=run_name,
                    register_model=RegisterModelInput(
                        name="concurrent-model",
                        artifact_uri=f"s3://ml/concurrent/{run_name}.bin",
                    ),
                )
            )
            return detail.model_versions[0].version
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_worker, "concurrent-run-1")
        f2 = pool.submit(_worker, "concurrent-run-2")
        versions = sorted([f1.result(), f2.result()])

    assert versions == [1, 2]
