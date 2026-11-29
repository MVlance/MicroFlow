from __future__ import annotations

from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from src.models import ModelVersion, Project, RegisteredModel, Run


class ModelRegistryRepository:
    _SORT_COLUMNS = {
        "created_at": RegisteredModel.created_at,
        "name": RegisteredModel.name,
        "id": RegisteredModel.id,
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_or_create_for_update(
        self,
        project_id: int,
        name: str,
        description: str | None = None,
    ) -> RegisteredModel:
        # insert or ignore followed by FOR UPDATE serializes version increments even for a new model.
        self.session.execute(
            pg_insert(RegisteredModel)
            .values(project_id=project_id, name=name, description=description)
            .on_conflict_do_nothing(index_elements=["project_id", "name"]),
        )
        model = self.session.scalar(
            select(RegisteredModel)
            .where(
                RegisteredModel.project_id == project_id,
                RegisteredModel.name == name,
            )
            .with_for_update(),
        )
        assert model is not None
        return model

    def lock_model_for_update(self, registered_model_id: int) -> RegisteredModel | None:
        return self.session.scalar(
            select(RegisteredModel)
            .where(RegisteredModel.id == registered_model_id)
            .with_for_update(),
        )

    def get_next_version_number(self, registered_model_id: int) -> int:
        next_version = self.session.scalar(
            select(func.coalesce(func.max(ModelVersion.version), 0) + 1).where(
                ModelVersion.registered_model_id == registered_model_id,
            ),
        )
        return int(next_version or 1)

    def create_version(
        self,
        *,
        registered_model_id: int,
        run_id: int,
        version: int,
        artifact_uri: str,
        stage: str = "none",
    ) -> ModelVersion:
        model_version = ModelVersion(
            registered_model_id=registered_model_id,
            run_id=run_id,
            version=version,
            stage=stage,
            artifact_uri=artifact_uri,
        )
        self.session.add(model_version)
        self.session.flush()
        return model_version

    def get_version_by_id(
        self,
        version_id: int,
        *,
        with_run: bool = False,
        refresh: bool = False,
    ) -> ModelVersion | None:
        stmt = select(ModelVersion).where(ModelVersion.id == version_id)
        if with_run:
            stmt = stmt.options(joinedload(ModelVersion.run))
        if refresh:
            # Force reload from DB after acquiring FOR UPDATE so concurrent stage changes are visible.
            stmt = stmt.execution_options(populate_existing=True)
        return self.session.scalar(stmt)

    def archive_current_production(
        self,
        registered_model_id: int,
        *,
        exclude_version_id: int,
    ) -> int | None:
        archived_id = self.session.scalar(
            update(ModelVersion)
            .where(
                ModelVersion.registered_model_id == registered_model_id,
                ModelVersion.stage == "production",
                ModelVersion.id != exclude_version_id,
            )
            .values(stage="archived", updated_at=func.now())
            .returning(ModelVersion.id),
        )
        self.session.flush()
        return archived_id

    def update_version_stage(self, version_id: int, target_stage: str) -> ModelVersion | None:
        updated = self.session.scalar(
            update(ModelVersion)
            .where(ModelVersion.id == version_id)
            .values(stage=target_stage, updated_at=func.now())
            .returning(ModelVersion.id),
        )
        if updated is None:
            return None
        self.session.flush()
        return self.get_version_by_id(version_id, refresh=True)

    def list_by_project_with_production(
        self,
        project_id: int,
        *,
        search: str | None = None,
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
            RegisteredModel.project_id == project_id,
            Project.deleted_at.is_(None),
        ]
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    RegisteredModel.name.ilike(pattern),
                    RegisteredModel.description.ilike(pattern),
                ),
            )

        total = self.session.scalar(
            select(func.count(RegisteredModel.id))
            .select_from(RegisteredModel)
            .join(Project, Project.id == RegisteredModel.project_id)
            .where(*conditions),
        ) or 0

        primary_order = sort_column.asc() if sort_order == "asc" else sort_column.desc()
        tie_order = RegisteredModel.id.asc() if sort_order == "asc" else RegisteredModel.id.desc()

        rows = self.session.execute(
            select(
                RegisteredModel.id,
                RegisteredModel.project_id,
                RegisteredModel.name,
                RegisteredModel.description,
                RegisteredModel.created_at,
                ModelVersion.id.label("production_version_id"),
                ModelVersion.version.label("production_version"),
                ModelVersion.artifact_uri.label("production_artifact_uri"),
                Run.id.label("production_run_id"),
                Run.name.label("production_run_name"),
                Run.status.label("production_run_status"),
            )
            .select_from(RegisteredModel)
            .join(Project, Project.id == RegisteredModel.project_id)
            .outerjoin(
                ModelVersion,
                and_(
                    ModelVersion.registered_model_id == RegisteredModel.id,
                    ModelVersion.stage == "production",
                ),
            )
            .outerjoin(Run, Run.id == ModelVersion.run_id)
            .where(*conditions)
            .order_by(primary_order, tie_order)
            .limit(limit)
            .offset(offset),
        ).mappings().all()

        return [dict(row) for row in rows], total
