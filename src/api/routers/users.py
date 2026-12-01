from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from src.api.dependencies import get_user_service
from src.schemas import PaginatedResponse, UserCreate, UserRead
from src.services import UserService

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    service: UserService = Depends(get_user_service),
) -> UserRead:
    return service.create_user(payload)


@router.get("", response_model=PaginatedResponse[UserRead])
def list_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: UserService = Depends(get_user_service),
) -> PaginatedResponse[UserRead]:
    return service.list_users(limit=limit, offset=offset)
