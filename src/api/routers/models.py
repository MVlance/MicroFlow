from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from src.api.dependencies import get_model_registry_service
from src.schemas import (
    PaginatedResponse,
    ProjectModelSummary,
    PromoteStageRequest,
    PromoteStageResponse,
    SortOrder,
)
from src.services import ModelRegistryService

router = APIRouter(prefix="/api/v1", tags=["models"])


@router.get(
    "/projects/{project_id}/models",
    response_model=PaginatedResponse[ProjectModelSummary],
)
def list_project_models(
    project_id: int = Path(..., gt=0),
    search: str | None = Query(default=None),
    sort_by: Literal["created_at", "name", "id"] = Query(default="created_at"),
    sort_order: SortOrder = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: ModelRegistryService = Depends(get_model_registry_service),
) -> PaginatedResponse[ProjectModelSummary]:
    return service.list_project_models(
        project_id,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/model-versions/{version_id}/stage",
    response_model=PromoteStageResponse,
)
def promote_model_version(
    payload: PromoteStageRequest,
    version_id: int = Path(..., gt=0),
    service: ModelRegistryService = Depends(get_model_registry_service),
) -> PromoteStageResponse:
    return service.promote_model_version(version_id, payload.target_stage)