from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.exceptions import (
    DuplicateEntityError,
    InactiveEntityError,
    ProjectNotFoundError,
    UserNotFoundError,
)
from src.repositories import ProjectRepository, UserRepository
from src.schemas import PaginatedResponse, ProjectCreate, ProjectRead
from src.services._errors import pg_error_info


class ProjectService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.projects = ProjectRepository(session)
        self.users = UserRepository(session)

    def create_project(self, payload: ProjectCreate) -> ProjectRead:
        try:
            owner = self.users.get_by_id(payload.owner_id, include_deleted=True)
            if owner is None:
                raise UserNotFoundError(
                    f"Owner user {payload.owner_id} not found",
                    details={"owner_id": payload.owner_id},
                )
            if owner.deleted_at is not None:
                raise InactiveEntityError(
                    f"Owner user {payload.owner_id} is deleted",
                    details={"owner_id": payload.owner_id},
                )

            project = self.projects.create(
                name=payload.name,
                description=payload.description,
                owner_id=owner.id,
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, constraint = pg_error_info(exc)
            if sqlstate == "23505":
                raise DuplicateEntityError(
                    f"Active project named '{payload.name}' already exists",
                    details={"name": payload.name, "constraint": constraint},
                ) from exc
            if sqlstate == "23503":
                raise UserNotFoundError(
                    f"Owner user {payload.owner_id} not found",
                    details={"owner_id": payload.owner_id},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

        return ProjectRead.model_validate(project)

    def list_projects(
        self,
        *,
        owner_id: int | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[ProjectRead]:
        projects, total = self.projects.list_active(
            owner_id=owner_id,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse[ProjectRead](
            items=[ProjectRead.model_validate(p) for p in projects],
            total=total,
            limit=limit,
            offset=offset,
        )

    def soft_delete_project(self, project_id: int) -> None:
        try:
            deleted = self.projects.soft_delete(project_id)
            if not deleted:
                raise ProjectNotFoundError(
                    f"Active project {project_id} not found",
                    details={"project_id": project_id},
                )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
