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
from src.services import AnalyticsService


def test_experiment_leaderboard_dense_rank_ties_direction_and_filters(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
) -> None:
    author = create_user(username="olena.s", email="olena@mlops.test")
    project = create_project(owner=author)
    exp_active = create_experiment(project=project, name="exp-active")
    exp_deleted = create_experiment(
        project=project,
        name="exp-deleted",
        deleted_at=datetime.now(timezone.utc),
    )

    create_run(
        experiment=exp_active,
        author=author,
        name="tie-a",
        status="completed",
        metrics=[("pr_auc", 0.80, 1), ("pr_auc", 0.90, 2), ("val_loss", 0.20, 1), ("val_loss", 0.14, 2)],
    )
    create_run(
        experiment=exp_active,
        author=author,
        name="tie-b",
        status="completed",
        metrics=[("pr_auc", 0.90, 1), ("val_loss", 0.11, 1)],
    )
    create_run(
        experiment=exp_active,
        author=author,
        name="rank-2",
        status="completed",
        metrics=[("pr_auc", 0.85, 1), ("val_loss", 0.18, 1)],
    )
    create_run(
        experiment=exp_active,
        author=author,
        name="rank-3",
        status="completed",
        metrics=[("pr_auc", 0.78, 1), ("val_loss", 0.25, 1)],
    )
    create_run(
        experiment=exp_active,
        author=author,
        name="rank-4-excluded",
        status="completed",
        metrics=[("pr_auc", 0.70, 1), ("val_loss", 0.40, 1)],
    )
    create_run(
        experiment=exp_active,
        author=author,
        name="failed-high-score",
        status="failed",
        metrics=[("pr_auc", 0.99, 1), ("val_loss", 0.01, 1)],
    )
    create_run(
        experiment=exp_deleted,
        author=author,
        name="deleted-exp-run",
        status="completed",
        metrics=[("pr_auc", 0.98, 1)],
    )

    service = AnalyticsService(db_session)

    desc_board = service.get_experiment_leaderboard(
        project.id,
        "pr_auc",
        higher_is_better=True,
        top_n=3,
    )
    assert [(e.run_name, e.best_metric_value, e.rank_in_experiment) for e in desc_board] == [
        ("tie-a", 0.90, 1),
        ("tie-b", 0.90, 1),
        ("rank-2", 0.85, 2),
        ("rank-3", 0.78, 3),
    ]
    assert all(e.author_username == "olena.s" for e in desc_board)

    asc_board = service.get_experiment_leaderboard(
        project.id,
        "val_loss",
        higher_is_better=False,
        top_n=2,
    )
    assert [(e.run_name, e.best_metric_value, e.rank_in_experiment) for e in asc_board] == [
        ("tie-b", 0.11, 1),
        ("tie-a", 0.14, 2),
    ]

    with pytest.raises(DomainValidationError):
        service.get_experiment_leaderboard(project.id, "   ")
    with pytest.raises(DomainValidationError):
        service.get_experiment_leaderboard(project.id, "pr_auc", top_n=0)
    with pytest.raises(ProjectNotFoundError):
        service.get_experiment_leaderboard(999999, "pr_auc")


def test_metric_progress_uses_final_step_lag_delta_and_rolling_avg_3(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
) -> None:
    author = create_user()
    project = create_project(owner=author)
    exp = create_experiment(project=project)
    base = datetime(2026, 10, 1, 9, 0, 0, tzinfo=timezone.utc)

    # run 1 has a higher intermediate step (0.95 at step 1) to prove DISTINCT ON picks final step (step 2 = 0.60)
    create_run(
        experiment=exp,
        author=author,
        name="run-1",
        status="completed",
        started_at=base,
        metrics=[("f1", 0.95, 1), ("f1", 0.60, 2)],
    )
    create_run(
        experiment=exp,
        author=author,
        name="run-2",
        status="completed",
        started_at=base + timedelta(hours=1),
        metrics=[("f1", 0.65, 1), ("f1", 0.70, 3)],
    )
    create_run(
        experiment=exp,
        author=author,
        name="run-failed",
        status="failed",
        started_at=base + timedelta(hours=1, minutes=30),
        metrics=[("f1", 0.10, 1)],
    )
    create_run(
        experiment=exp,
        author=author,
        name="run-3",
        status="completed",
        started_at=base + timedelta(hours=2),
        metrics=[("f1", 0.80, 2)],
    )
    create_run(
        experiment=exp,
        author=author,
        name="run-4",
        status="completed",
        started_at=base + timedelta(hours=3),
        metrics=[("f1", 0.75, 4)],
    )

    service = AnalyticsService(db_session)
    points = service.get_metric_progress(exp.id, "f1")

    assert [p.run_name for p in points] == ["run-1", "run-2", "run-3", "run-4"]
    assert [p.final_step for p in points] == [2, 3, 2, 4]

    assert points[0].metric_value == pytest.approx(0.60)
    assert points[0].previous_value is None
    assert points[0].delta_from_prev is None
    assert points[0].rolling_avg_3 == pytest.approx(0.60)

    assert points[1].metric_value == pytest.approx(0.70)
    assert points[1].previous_value == pytest.approx(0.60)
    assert points[1].delta_from_prev == pytest.approx(0.10)
    assert points[1].rolling_avg_3 == pytest.approx((0.60 + 0.70) / 2)

    assert points[2].metric_value == pytest.approx(0.80)
    assert points[2].previous_value == pytest.approx(0.70)
    assert points[2].delta_from_prev == pytest.approx(0.10)
    assert points[2].rolling_avg_3 == pytest.approx((0.60 + 0.70 + 0.80) / 3)

    assert points[3].metric_value == pytest.approx(0.75)
    assert points[3].previous_value == pytest.approx(0.80)
    assert points[3].delta_from_prev == pytest.approx(-0.05)
    assert points[3].rolling_avg_3 == pytest.approx((0.70 + 0.80 + 0.75) / 3)

    with pytest.raises(DomainValidationError):
        service.get_metric_progress(exp.id, "  ")
    with pytest.raises(ExperimentNotFoundError):
        service.get_metric_progress(999999, "f1")


def test_projects_performance_summary_having_and_no_deployment_fanout(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    owner = create_user(username="dmytro.k", email="dmytro@mlops.test")

    proj_a = create_project(owner=owner, name="proj-multi-models")
    exp_a = create_experiment(project=proj_a)
    r_a1 = create_run(experiment=exp_a, author=owner, status="completed", duration_sec=100.0)
    create_run(experiment=exp_a, author=owner, status="completed", duration_sec=200.0)
    create_run(experiment=exp_a, author=owner, status="completed", duration_sec=300.0)
    create_run(experiment=exp_a, author=owner, status="failed", duration_sec=40.0)

    # link three model versions (including two on the same run r_a1) to verify CTE prevents run/duration fan out
    m_a1 = create_registered_model(project=proj_a, name="model-a1")
    m_a2 = create_registered_model(project=proj_a, name="model-a2")
    create_model_version(registered_model=m_a1, run=r_a1, version=1, stage="archived")
    create_model_version(registered_model=m_a1, run=r_a1, version=2, stage="production")
    create_model_version(registered_model=m_a2, run=r_a1, version=1, stage="production")

    proj_b = create_project(owner=owner, name="proj-all-green")
    exp_b = create_experiment(project=proj_b)
    for dur in (50.0, 70.0, 90.0):
        create_run(experiment=exp_b, author=owner, status="completed", duration_sec=dur)

    proj_small = create_project(owner=owner, name="proj-under-threshold")
    exp_small = create_experiment(project=proj_small)
    create_run(experiment=exp_small, author=owner, status="completed", duration_sec=20.0)
    create_run(experiment=exp_small, author=owner, status="completed", duration_sec=30.0)

    proj_deleted = create_project(
        owner=owner,
        name="proj-deleted",
        deleted_at=datetime.now(timezone.utc),
    )
    exp_deleted = create_experiment(project=proj_deleted)
    for _ in range(4):
        create_run(experiment=exp_deleted, author=owner, status="completed", duration_sec=10.0)

    service = AnalyticsService(db_session)
    summary = service.get_projects_performance_summary(min_runs=3)

    assert [item.project_name for item in summary] == ["proj-all-green", "proj-multi-models"]

    green, multi = summary
    assert green.total_runs == 3
    assert green.completed_runs == 3
    assert green.failed_runs == 0
    assert green.success_rate_pct == pytest.approx(100.0)
    assert green.total_duration_sec == pytest.approx(210.0)
    assert green.avg_duration_sec == pytest.approx(70.0)
    assert green.prod_models_count == 0
    assert green.total_model_versions == 0

    assert multi.total_runs == 4
    assert multi.completed_runs == 3
    assert multi.failed_runs == 1
    assert multi.success_rate_pct == pytest.approx(75.0)
    assert multi.total_duration_sec == pytest.approx(640.0)
    assert multi.avg_duration_sec == pytest.approx(160.0)
    assert multi.prod_models_count == 2
    assert multi.total_model_versions == 3

    with_two = service.get_projects_performance_summary(min_runs=2)
    assert len(with_two) == 3

    with pytest.raises(DomainValidationError):
        service.get_projects_performance_summary(min_runs=0)
