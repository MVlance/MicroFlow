from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, Response, status

from src.api.dependencies import get_project_service
from src.schemas import PaginatedResponse, ProjectCreate, ProjectRead
from src.services import ProjectService

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    service: ProjectService = Depends(get_project_service),
) -> ProjectRead:
    return service.create_project(payload)


@router.get("", response_model=PaginatedResponse[ProjectRead])
def list_projects(
    owner_id: int | None = Query(default=None, gt=0),
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: ProjectService = Depends(get_project_service),
) -> PaginatedResponse[ProjectRead]:
    return service.list_projects(
        owner_id=owner_id,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def soft_delete_project(
    project_id: int = Path(..., gt=0),
    service: ProjectService = Depends(get_project_service),
) -> Response:
    service.soft_delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)