from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.schemas import (
    ExperimentCreate,
    ExperimentRead,
    LogCompletedRunRequest,
    ModelVersionRead,
    PaginatedResponse,
    ProjectCreate,
    ProjectRead,
    RegisterModelInput,
    RunDetailRead,
    RunMetricIn,
    RunParamIn,
    UserCreate,
    UserRead,
)


def test_user_create_trims_and_validates_email() -> None:
    user = UserCreate(username="  olena.s  ", email="  olena@mlops.local  ", role="admin")

    assert user.username == "olena.s"
    assert user.email == "olena@mlops.local"
    assert user.role == "admin"


@pytest.mark.parametrize("bad_email", ["plain", "@mlops.local", "user@localhost", "user@.local", "user@local."])
def test_user_create_rejects_invalid_email(bad_email: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate(username="taras.m", email=bad_email)


def test_user_create_rejects_blank_username_and_unknown_role() -> None:
    with pytest.raises(ValidationError):
        UserCreate(username="   ", email="a@b.io")
    with pytest.raises(ValidationError):
        UserCreate(username="taras.m", email="a@b.io", role="superuser")  # type: ignore[arg-type]


def test_project_and_experiment_create_reject_blank_names_and_bad_owner_id() -> None:
    with pytest.raises(ValidationError):
        ProjectCreate(name="   ", owner_id=1)
    with pytest.raises(ValidationError):
        ProjectCreate(name="fraud-scoring", owner_id=0)
    with pytest.raises(ValidationError):
        ExperimentCreate(name="   ")
    with pytest.raises(ValidationError):
        RegisterModelInput(name="fraud-v1", artifact_uri="   ")


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_run_metric_in_rejects_non_finite_values(bad_value: float) -> None:
    with pytest.raises(ValidationError):
        RunMetricIn(metric_key="val_loss", metric_value=bad_value, step=1)


def test_run_metric_in_rejects_negative_step() -> None:
    with pytest.raises(ValidationError):
        RunMetricIn(metric_key="val_loss", metric_value=0.12, step=-1)


def test_log_completed_run_request_accepts_full_payload() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=90)

    req = LogCompletedRunRequest(
        experiment_id=1,
        author_id=2,
        name="  lgbm-run-1  ",
        started_at=started,
        ended_at=ended,
        params=[RunParamIn(param_key="  lr ", param_value="0.05")],
        metrics=[RunMetricIn(metric_key=" pr_auc ", metric_value=0.88, step=3)],
        register_model=RegisterModelInput(
            name="  fraud-scorer  ",
            artifact_uri="  s3://bucket/model.txt  ",
        ),
    )

    assert req.name == "lgbm-run-1"
    assert req.params[0].param_key == "lr"
    assert req.metrics[0].metric_key == "pr_auc"
    assert req.register_model is not None
    assert req.register_model.name == "fraud-scorer"
    assert req.register_model.artifact_uri == "s3://bucket/model.txt"


def test_log_completed_run_request_rejects_invalid_time_bounds_and_duration() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    earlier = started - timedelta(seconds=5)
    naive = datetime(2026, 10, 1, 10, 5, 0)

    with pytest.raises(ValidationError):
        LogCompletedRunRequest(
            experiment_id=1,
            author_id=1,
            name="bad-order",
            started_at=started,
            ended_at=earlier,
        )

    with pytest.raises(ValidationError):
        LogCompletedRunRequest(
            experiment_id=1,
            author_id=1,
            name="mixed-tz",
            started_at=started,
            ended_at=naive,
        )

    with pytest.raises(ValidationError):
        LogCompletedRunRequest(
            experiment_id=1,
            author_id=1,
            name="neg-duration",
            started_at=started,
            ended_at=started + timedelta(seconds=10),
            duration_sec=-1.0,
        )

    with pytest.raises(ValidationError):
        LogCompletedRunRequest(
            experiment_id=1,
            author_id=1,
            name="nan-duration",
            started_at=started,
            ended_at=started + timedelta(seconds=10),
            duration_sec=float("nan"),
        )


def test_paginated_response_enforces_bounds() -> None:
    page = PaginatedResponse[int](items=[1, 2], total=2, limit=200, offset=0)
    assert page.limit == 200

    with pytest.raises(ValidationError):
        PaginatedResponse[int](items=[], total=0, limit=0, offset=0)
    with pytest.raises(ValidationError):
        PaginatedResponse[int](items=[], total=0, limit=201, offset=0)
    with pytest.raises(ValidationError):
        PaginatedResponse[int](items=[], total=0, limit=20, offset=-1)
    with pytest.raises(ValidationError):
        PaginatedResponse[int](items=[], total=-1, limit=20, offset=0)


def test_read_schemas_validate_from_orm_like_objects() -> None:
    now = datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)

    user = UserRead.model_validate(
        SimpleNamespace(id=1, username="dmytro.k", email="d@mlops.io", role="admin", created_at=now),
    )
    project = ProjectRead.model_validate(
        SimpleNamespace(id=1, name="fraud", description=None, owner_id=1, created_at=now),
    )
    experiment = ExperimentRead.model_validate(
        SimpleNamespace(id=1, project_id=1, name="exp1", hypothesis="test", created_at=now),
    )
    version = ModelVersionRead.model_validate(
        SimpleNamespace(
            id=1,
            registered_model_id=1,
            run_id=1,
            version=1,
            stage="none",
            artifact_uri="s3://b/m.bin",
            created_at=now,
            updated_at=now,
        ),
    )
    run_detail = RunDetailRead.model_validate(
        SimpleNamespace(
            id=1,
            experiment_id=1,
            author_id=1,
            author_username="dmytro.k",
            name="run-1",
            status="completed",
            duration_sec=12.0,
            started_at=now,
            ended_at=now,
            params=[SimpleNamespace(id=1, param_key="lr", param_value="0.05")],
            metrics=[SimpleNamespace(id=1, metric_key="pr_auc", metric_value=0.9, step=1, recorded_at=now)],
            model_versions=[version],
        ),
    )

    assert user.id == 1
    assert project.name == "fraud"
    assert experiment.project_id == 1
    assert run_detail.params[0].param_key == "lr"
    assert run_detail.metrics[0].metric_value == 0.9
    assert run_detail.model_versions[0].version == 1
