from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, joinedload, selectinload

from src.models import Experiment, Project, Run, RunMetric, RunParam, User


class RunRepository:
    _SORT_COLUMNS = {
        "started_at": Run.started_at,
        "duration_sec": Run.duration_sec,
        "name": Run.name,
        "id": Run.id,
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        experiment_id: int,
        author_id: int,
        name: str,
        status: str,
        duration_sec: float | None,
        started_at: datetime,
        ended_at: datetime | None,
    ) -> Run:
        run = Run(
            experiment_id=experiment_id,
            author_id=author_id,
            name=name,
            status=status,
            duration_sec=duration_sec,
            started_at=started_at,
            ended_at=ended_at,
        )
        self.session.add(run)
        self.session.flush()
        return run

    def bulk_insert_params(self, run_id: int, params: Sequence[dict[str, str]]) -> None:
        if not params:
            return
        rows = [
            {
                "run_id": run_id,
                "param_key": item["param_key"],
                "param_value": item["param_value"],
            }
            for item in params
        ]
        self.session.execute(insert(RunParam), rows)
        self.session.flush()

    def bulk_insert_metrics(self, run_id: int, metrics: Sequence[dict[str, Any]]) -> None:
        if not metrics:
            return
        default_recorded_at = datetime.now(timezone.utc)
        rows = [
            {
                "run_id": run_id,
                "metric_key": item["metric_key"],
                "metric_value": item["metric_value"],
                "step": item["step"],
                # Keep uniform keys across batch rows so PostgreSQL does not receive NULL for NOT NULL recorded_at.
                "recorded_at": item.get("recorded_at") or default_recorded_at,
            }
            for item in metrics
        ]
        self.session.execute(insert(RunMetric), rows)
        self.session.flush()

    def get_by_id(self, run_id: int) -> Run | None:
        return self.session.scalar(select(Run).where(Run.id == run_id))

    def get_detail_by_id(self, run_id: int) -> Run | None:
        stmt = (
            select(Run)
            .join(Experiment, Experiment.id == Run.experiment_id)
            .join(Project, Project.id == Experiment.project_id)
            .where(
                Run.id == run_id,
                Experiment.deleted_at.is_(None),
                Project.deleted_at.is_(None),
            )
            .options(
                joinedload(Run.author),
                selectinload(Run.params),
                selectinload(Run.metrics),
                selectinload(Run.model_versions),
            )
            .execution_options(populate_existing=True)
        )
        return self.session.scalar(stmt)

    def hard_delete(self, run_id: int) -> bool:
        result = self.session.execute(delete(Run).where(Run.id == run_id))
        self.session.flush()
        return result.rowcount > 0

    def list_by_experiment(
        self,
        experiment_id: int,
        *,
        status: str | None = None,
        min_duration_sec: float | None = None,
        max_duration_sec: float | None = None,
        sort_by: str = "started_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        sort_column = self._SORT_COLUMNS.get(sort_by)
        if sort_column is None:
            raise ValueError(f"Unsupported sort_by column: {sort_by}")
        if sort_order not in {"asc", "desc"}:
            raise ValueError(f"Unsupported sort_order: {sort_order}")

        conditions = [
            Run.experiment_id == experiment_id,
            Experiment.deleted_at.is_(None),
            Project.deleted_at.is_(None),
            User.deleted_at.is_(None),
        ]
        if status is not None:
            conditions.append(Run.status == status)
        if min_duration_sec is not None:
            conditions.append(Run.duration_sec >= min_duration_sec)
        if max_duration_sec is not None:
            conditions.append(Run.duration_sec <= max_duration_sec)

        total = self.session.scalar(
            select(func.count(Run.id))
            .select_from(Run)
            .join(Experiment, Experiment.id == Run.experiment_id)
            .join(Project, Project.id == Experiment.project_id)
            .join(User, User.id == Run.author_id)
            .where(*conditions),
        ) or 0

        primary_order = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        tie_order = Run.id.asc() if sort_order == "asc" else Run.id.desc()

        rows = self.session.execute(
            select(
                Run.id,
                Run.experiment_id,
                Run.author_id,
                User.username.label("author_username"),
                Run.name,
                Run.status,
                Run.duration_sec,
                Run.started_at,
                Run.ended_at,
            )
            .select_from(Run)
            .join(Experiment, Experiment.id == Run.experiment_id)
            .join(Project, Project.id == Experiment.project_id)
            .join(User, User.id == Run.author_id)
            .where(*conditions)
            .order_by(primary_order, tie_order)
            .limit(limit)
            .offset(offset),
        ).mappings().all()

        return [dict(row) for row in rows], total
