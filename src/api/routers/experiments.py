from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status

from src.api.dependencies import get_experiment_service
from src.schemas import (
    ExperimentCreate,
    ExperimentListItem,
    ExperimentRead,
    PaginatedResponse,
    SortOrder,
)
from src.services import ExperimentService

router = APIRouter(prefix="/api/v1", tags=["experiments"])


@router.post(
    "/projects/{project_id}/experiments",
    response_model=ExperimentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_experiment(
    payload: ExperimentCreate,
    project_id: int = Path(..., gt=0),
    service: ExperimentService = Depends(get_experiment_service),
) -> ExperimentRead:
    return service.create_experiment(project_id, payload)


@router.get(
    "/projects/{project_id}/experiments",
    response_model=PaginatedResponse[ExperimentListItem],
)
def list_project_experiments(
    project_id: int = Path(..., gt=0),
    search: str | None = Query(default=None),
    created_after: datetime | None = Query(default=None),
    sort_by: Literal["created_at", "name", "id"] = Query(default="created_at"),
    sort_order: SortOrder = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: ExperimentService = Depends(get_experiment_service),
) -> PaginatedResponse[ExperimentListItem]:
    return service.list_project_experiments(
        project_id,
        search=search,
        created_after=created_after,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.delete(
    "/experiments/{experiment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def soft_delete_experiment(
    experiment_id: int = Path(..., gt=0),
    service: ExperimentService = Depends(get_experiment_service),
) -> Response:
    service.soft_delete_experiment(experiment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)