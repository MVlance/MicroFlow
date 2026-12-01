from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Response, status

from src.api.dependencies import get_run_service
from src.schemas import (
    LogCompletedRunRequest,
    PaginatedResponse,
    RunDetailRead,
    RunListItem,
    RunStatus,
    SortOrder,
)
from src.services import RunService

router = APIRouter(prefix="/api/v1", tags=["runs"])


@router.get(
    "/experiments/{experiment_id}/runs",
    response_model=PaginatedResponse[RunListItem],
)
def list_experiment_runs(
    experiment_id: int = Path(..., gt=0),
    run_status: RunStatus | None = Query(default=None, alias="status"),
    min_duration_sec: float | None = Query(default=None, ge=0),
    max_duration_sec: float | None = Query(default=None, ge=0),
    sort_by: Literal["started_at", "duration_sec", "name", "id"] = Query(default="started_at"),
    sort_order: SortOrder = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: RunService = Depends(get_run_service),
) -> PaginatedResponse[RunListItem]:
    return service.list_experiment_runs(
        experiment_id,
        status=run_status,
        min_duration_sec=min_duration_sec,
        max_duration_sec=max_duration_sec,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/runs/log-completed",
    response_model=RunDetailRead,
    status_code=status.HTTP_201_CREATED,
)
def log_completed_run(
    payload: LogCompletedRunRequest,
    service: RunService = Depends(get_run_service),
) -> RunDetailRead:
    return service.log_completed_run(payload)


@router.get("/runs/{run_id}", response_model=RunDetailRead)
def get_run_detail(
    run_id: int = Path(..., gt=0),
    service: RunService = Depends(get_run_service),
) -> RunDetailRead:
    return service.get_run_detail(run_id)


@router.delete(
    "/runs/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def hard_delete_run(
    run_id: int = Path(..., gt=0),
    service: RunService = Depends(get_run_service),
) -> Response:
    service.hard_delete_run(run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
