from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.exceptions import (
    ConcurrentModificationError,
    DomainValidationError,
    DuplicateEntityError,
    ModelVersionNotFoundError,
    ProjectNotFoundError,
    RegisteredModelNotFoundError,
    RunNotEligibleForPromotionError,
)
from src.repositories import ModelRegistryRepository, ProjectRepository
from src.schemas import (
    ModelVersionRead,
    PaginatedResponse,
    ProjectModelSummary,
    PromoteStageResponse,
)
from src.services._errors import pg_error_info
from src.services.validators import validate_stage_transition


class ModelRegistryService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.projects = ProjectRepository(session)
        self.model_registry = ModelRegistryRepository(session)

    def promote_model_version(
        self,
        version_id: int,
        target_stage: str,
    ) -> PromoteStageResponse:
        """Promote a model version under a row-level lock on its parent registered model."""
        try:
            initial = self.model_registry.get_version_by_id(version_id)
            if initial is None:
                raise ModelVersionNotFoundError(
                    f"Model version {version_id} not found",
                    details={"version_id": version_id},
                )

            locked_model = self.model_registry.lock_model_for_update(initial.registered_model_id)
            if locked_model is None:
                raise RegisteredModelNotFoundError(
                    f"Registered model {initial.registered_model_id} not found",
                    details={"registered_model_id": initial.registered_model_id},
                )

            # Re-read under FOR UPDATE so concurrent stage transitions are never validated on stale data.
            version = self.model_registry.get_version_by_id(
                version_id,
                with_run=True,
                refresh=True,
            )
            if version is None:
                raise ModelVersionNotFoundError(
                    f"Model version {version_id} not found",
                    details={"version_id": version_id},
                )

            validate_stage_transition(version.stage, target_stage)

            if target_stage in {"staging", "production"} and version.run.status != "completed":
                raise RunNotEligibleForPromotionError(
                    f"Run {version.run_id} has status '{version.run.status}' and cannot be promoted to '{target_stage}'",
                    details={
                        "version_id": version.id,
                        "run_id": version.run_id,
                        "run_status": version.run.status,
                        "target_stage": target_stage,
                    },
                )

            archived_previous_id: int | None = None
            if target_stage == "production":
                # Archive and flush first so uq_single_prod_version is never violated during the swap.
                archived_previous_id = self.model_registry.archive_current_production(
                    version.registered_model_id,
                    exclude_version_id=version.id,
                )

            updated = self.model_registry.update_version_stage(version.id, target_stage)
            if updated is None:
                raise ModelVersionNotFoundError(
                    f"Model version {version_id} not found",
                    details={"version_id": version_id},
                )

            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, constraint = pg_error_info(exc)
            if sqlstate == "23505" and constraint == "uq_single_prod_version":
                raise ConcurrentModificationError(
                    "Concurrent production promotion conflicted on this model",
                    details={"version_id": version_id, "constraint": constraint},
                ) from exc
            if sqlstate == "23505":
                raise DuplicateEntityError(
                    "Model version update violated a unique constraint",
                    details={"constraint": constraint} if constraint else {},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

        return PromoteStageResponse(
            version=ModelVersionRead.model_validate(updated),
            archived_previous_version_id=archived_previous_id,
        )

    def list_project_models(
        self,
        project_id: int,
        *,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[ProjectModelSummary]:
        if self.projects.get_by_id(project_id) is None:
            raise ProjectNotFoundError(
                f"Active project {project_id} not found",
                details={"project_id": project_id},
            )

        try:
            rows, total = self.model_registry.list_by_project_with_production(
                project_id,
                search=search,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
            )
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

        return PaginatedResponse[ProjectModelSummary](
            items=[ProjectModelSummary.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
