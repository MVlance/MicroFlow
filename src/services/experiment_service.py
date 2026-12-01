from __future__ import annotations

from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.exceptions import (
    DomainValidationError,
    DuplicateEntityError,
    ExperimentNotFoundError,
    InactiveEntityError,
    ProjectNotFoundError,
)
from src.repositories import ExperimentRepository, ProjectRepository
from src.schemas import (
    ExperimentCreate,
    ExperimentListItem,
    ExperimentRead,
    PaginatedResponse,
)
from src.services._errors import pg_error_info


class ExperimentService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.projects = ProjectRepository(session)
        self.experiments = ExperimentRepository(session)

    def create_experiment(self, project_id: int, payload: ExperimentCreate) -> ExperimentRead:
        try:
            project = self.projects.get_by_id(project_id, include_deleted=True)
            if project is None:
                raise ProjectNotFoundError(
                    f"Project {project_id} not found",
                    details={"project_id": project_id},
                )
            if project.deleted_at is not None:
                raise InactiveEntityError(
                    f"Project {project_id} is deleted",
                    details={"project_id": project_id},
                )

            experiment = self.experiments.create(
                project_id=project.id,
                name=payload.name,
                hypothesis=payload.hypothesis,
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, constraint = pg_error_info(exc)
            if sqlstate == "23505":
                raise DuplicateEntityError(
                    f"Active experiment named '{payload.name}' already exists in project {project_id}",
                    details={"project_id": project_id, "name": payload.name, "constraint": constraint},
                ) from exc
            if sqlstate == "23503":
                raise ProjectNotFoundError(
                    f"Project {project_id} not found",
                    details={"project_id": project_id},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

        return ExperimentRead.model_validate(experiment)

    def list_project_experiments(
        self,
        project_id: int,
        *,
        search: str | None = None,
        created_after: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[ExperimentListItem]:
        if self.projects.get_by_id(project_id) is None:
            raise ProjectNotFoundError(
                f"Active project {project_id} not found",
                details={"project_id": project_id},
            )

        try:
            rows, total = self.experiments.list_active_by_project(
                project_id,
                search=search,
                created_after=created_after,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
            )
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

        return PaginatedResponse[ExperimentListItem](
            items=[ExperimentListItem.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def soft_delete_experiment(self, experiment_id: int) -> None:
        try:
            deleted = self.experiments.soft_delete(experiment_id)
            if not deleted:
                raise ExperimentNotFoundError(
                    f"Active experiment {experiment_id} not found",
                    details={"experiment_id": experiment_id},
                )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
