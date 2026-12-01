from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.exceptions import (
    DomainValidationError,
    DuplicateEntityError,
    EntityNotFoundError,
    ExperimentNotFoundError,
    InactiveEntityError,
    RunLinkedToModelError,
    RunNotFoundError,
    UserNotFoundError,
)
from src.models import Run
from src.repositories import (
    ExperimentRepository,
    ModelRegistryRepository,
    RunRepository,
    UserRepository,
)
from src.schemas import (
    LogCompletedRunRequest,
    ModelVersionRead,
    PaginatedResponse,
    RunDetailRead,
    RunListItem,
    RunMetricRead,
    RunParamRead,
)
from src.services._errors import pg_error_info
from src.services.validators import (
    validate_run_metrics,
    validate_run_params,
    validate_run_timestamps,
)


class RunService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.experiments = ExperimentRepository(session)
        self.runs = RunRepository(session)
        self.model_registry = ModelRegistryRepository(session)

    def log_completed_run(self, payload: LogCompletedRunRequest) -> RunDetailRead:
        """Atomically create a completed run with params, metrics, and an optional model version."""
        duration_sec = validate_run_timestamps(
            payload.started_at,
            payload.ended_at,
            payload.duration_sec,
        )
        validate_run_params(payload.params)
        validate_run_metrics(payload.metrics)

        try:
            experiment = self.experiments.get_by_id(payload.experiment_id, include_deleted=True)
            if experiment is None:
                raise ExperimentNotFoundError(
                    f"Experiment {payload.experiment_id} not found",
                    details={"experiment_id": payload.experiment_id},
                )
            if experiment.deleted_at is not None:
                raise InactiveEntityError(
                    f"Experiment {payload.experiment_id} is deleted",
                    details={"experiment_id": payload.experiment_id},
                )
            if experiment.project.deleted_at is not None:
                raise InactiveEntityError(
                    f"Parent project {experiment.project_id} is deleted",
                    details={"project_id": experiment.project_id},
                )

            author = self.users.get_by_id(payload.author_id, include_deleted=True)
            if author is None:
                raise UserNotFoundError(
                    f"Author user {payload.author_id} not found",
                    details={"author_id": payload.author_id},
                )
            if author.deleted_at is not None:
                raise InactiveEntityError(
                    f"Author user {payload.author_id} is deleted",
                    details={"author_id": payload.author_id},
                )

            run = self.runs.create(
                experiment_id=experiment.id,
                author_id=author.id,
                name=payload.name,
                status="completed",
                duration_sec=duration_sec,
                started_at=payload.started_at,
                ended_at=payload.ended_at,
            )

            self.runs.bulk_insert_params(
                run.id,
                [
                    {"param_key": p.param_key.strip(), "param_value": p.param_value}
                    for p in payload.params
                ],
            )
            self.runs.bulk_insert_metrics(
                run.id,
                [
                    {
                        "metric_key": m.metric_key.strip(),
                        "metric_value": m.metric_value,
                        "step": m.step,
                        "recorded_at": m.recorded_at,
                    }
                    for m in payload.metrics
                ],
            )

            if payload.register_model is not None:
                model = self.model_registry.get_or_create_for_update(
                    project_id=experiment.project_id,
                    name=payload.register_model.name,
                    description=payload.register_model.description,
                )
                next_version = self.model_registry.get_next_version_number(model.id)
                self.model_registry.create_version(
                    registered_model_id=model.id,
                    run_id=run.id,
                    version=next_version,
                    artifact_uri=payload.register_model.artifact_uri,
                    stage="none",
                )

            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, constraint = pg_error_info(exc)
            if sqlstate == "23505":
                raise DuplicateEntityError(
                    "Duplicate entry violated a unique constraint while logging run",
                    details={"constraint": constraint} if constraint else {},
                ) from exc
            if sqlstate == "23503":
                raise EntityNotFoundError(
                    "Referenced entity does not exist",
                    details={"constraint": constraint} if constraint else {},
                ) from exc
            if sqlstate == "23514":
                raise DomainValidationError(
                    "Run data violated a database check constraint",
                    details={"constraint": constraint} if constraint else {},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

        detail = self.runs.get_detail_by_id(run.id)
        assert detail is not None
        return self._to_detail_read(detail)

    def get_run_detail(self, run_id: int) -> RunDetailRead:
        run = self.runs.get_detail_by_id(run_id)
        if run is None:
            raise RunNotFoundError(
                f"Run {run_id} not found",
                details={"run_id": run_id},
            )
        return self._to_detail_read(run)

    def list_experiment_runs(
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
    ) -> PaginatedResponse[RunListItem]:
        if self.experiments.get_by_id(experiment_id) is None:
            raise ExperimentNotFoundError(
                f"Active experiment {experiment_id} not found",
                details={"experiment_id": experiment_id},
            )
        if (
            min_duration_sec is not None
            and max_duration_sec is not None
            and min_duration_sec > max_duration_sec
        ):
            raise DomainValidationError(
                "min_duration_sec cannot be greater than max_duration_sec",
                details={
                    "min_duration_sec": min_duration_sec,
                    "max_duration_sec": max_duration_sec,
                },
            )

        try:
            rows, total = self.runs.list_by_experiment(
                experiment_id,
                status=status,
                min_duration_sec=min_duration_sec,
                max_duration_sec=max_duration_sec,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
            )
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

        return PaginatedResponse[RunListItem](
            items=[RunListItem.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def hard_delete_run(self, run_id: int) -> None:
        try:
            deleted = self.runs.hard_delete(run_id)
            if not deleted:
                raise RunNotFoundError(
                    f"Run {run_id} not found",
                    details={"run_id": run_id},
                )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, _ = pg_error_info(exc)
            if sqlstate == "23503":
                raise RunLinkedToModelError(
                    f"Cannot hard-delete run {run_id} because it is referenced by registered model versions",
                    details={"run_id": run_id},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _to_detail_read(run: Run) -> RunDetailRead:
        return RunDetailRead(
            id=run.id,
            experiment_id=run.experiment_id,
            author_id=run.author_id,
            author_username=run.author.username,
            name=run.name,
            status=run.status,  # type: ignore[arg-type]
            duration_sec=run.duration_sec,
            started_at=run.started_at,
            ended_at=run.ended_at,
            params=[
                RunParamRead.model_validate(p)
                for p in sorted(run.params, key=lambda p: p.param_key)
            ],
            metrics=[
                RunMetricRead.model_validate(m)
                for m in sorted(run.metrics, key=lambda m: (m.metric_key, m.step))
            ],
            model_versions=[
                ModelVersionRead.model_validate(mv)
                for mv in sorted(run.model_versions, key=lambda mv: mv.id)
            ],
        )