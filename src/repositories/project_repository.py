from __future__ import annotations

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from src.models import Experiment, Project


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, name: str, description: str | None, owner_id: int) -> Project:
        project = Project(name=name, description=description, owner_id=owner_id)
        self.session.add(project)
        self.session.flush()
        return project

    def get_by_id(self, project_id: int, *, include_deleted: bool = False) -> Project | None:
        stmt = select(Project).where(Project.id == project_id)
        if not include_deleted:
            stmt = stmt.where(Project.deleted_at.is_(None))
        return self.session.scalar(stmt)

    def list_active(
        self,
        *,
        owner_id: int | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Project], int]:
        conditions = [Project.deleted_at.is_(None)]
        if owner_id is not None:
            conditions.append(Project.owner_id == owner_id)
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    Project.name.ilike(pattern),
                    Project.description.ilike(pattern),
                ),
            )

        total = self.session.scalar(
            select(func.count(Project.id)).where(*conditions),
        ) or 0
        items = list(
            self.session.scalars(
                select(Project)
                .where(*conditions)
                .order_by(Project.created_at.desc(), Project.id.desc())
                .limit(limit)
                .offset(offset),
            ).all(),
        )
        return items, total

    def soft_delete(self, project_id: int) -> bool:
        now = func.now()
        result = self.session.execute(
            update(Project)
            .where(Project.id == project_id, Project.deleted_at.is_(None))
            .values(deleted_at=now),
        )
        if result.rowcount == 0:
            return False

        self.session.execute(
            update(Experiment)
            .where(Experiment.project_id == project_id, Experiment.deleted_at.is_(None))
            .values(deleted_at=now),
        )
        self.session.flush()
        return True
