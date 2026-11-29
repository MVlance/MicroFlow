from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from src.models import Experiment, Project, User


class ExperimentRepository:
    _SORT_COLUMNS = {
        "created_at": Experiment.created_at,
        "name": Experiment.name,
        "id": Experiment.id,
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, project_id: int, name: str, hypothesis: str | None) -> Experiment:
        experiment = Experiment(project_id=project_id, name=name, hypothesis=hypothesis)
        self.session.add(experiment)
        self.session.flush()
        return experiment

    def get_by_id(self, experiment_id: int, *, include_deleted: bool = False) -> Experiment | None:
        stmt = (
            select(Experiment)
            .options(joinedload(Experiment.project))
            .where(Experiment.id == experiment_id)
        )
        if not include_deleted:
            stmt = stmt.join(Experiment.project).where(
                Experiment.deleted_at.is_(None),
                Project.deleted_at.is_(None),
            )
        return self.session.scalar(stmt)

    def soft_delete(self, experiment_id: int) -> bool:
        result = self.session.execute(
            update(Experiment)
            .where(Experiment.id == experiment_id, Experiment.deleted_at.is_(None))
            .values(deleted_at=func.now()),
        )
        self.session.flush()
        return result.rowcount > 0

    def list_active_by_project(
        self,
        project_id: int,
        *,
        search: str | None = None,
        created_after: datetime | None = None,
        sort_by: str = "created_at",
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
            Experiment.project_id == project_id,
            Experiment.deleted_at.is_(None),
            Project.deleted_at.is_(None),
            User.deleted_at.is_(None),
        ]
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    Experiment.name.ilike(pattern),
                    Experiment.hypothesis.ilike(pattern),
                ),
            )
        if created_after is not None:
            conditions.append(Experiment.created_at >= created_after)

        total = self.session.scalar(
            select(func.count(Experiment.id))
            .select_from(Experiment)
            .join(Project, Project.id == Experiment.project_id)
            .join(User, User.id == Project.owner_id)
            .where(*conditions),
        ) or 0

        primary_order = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        tie_order = Experiment.id.asc() if sort_order == "asc" else Experiment.id.desc()

        rows = self.session.execute(
            select(
                Experiment.id,
                Experiment.project_id,
                Experiment.name,
                Experiment.hypothesis,
                Experiment.created_at,
                User.id.label("owner_id"),
                User.username.label("owner_username"),
            )
            .select_from(Experiment)
            .join(Project, Project.id == Experiment.project_id)
            .join(User, User.id == Project.owner_id)
            .where(*conditions)
            .order_by(primary_order, tie_order)
            .limit(limit)
            .offset(offset),
        ).mappings().all()

        return [dict(row) for row in rows], total
