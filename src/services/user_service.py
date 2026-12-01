from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.exceptions import DuplicateEntityError
from src.repositories import UserRepository
from src.schemas import PaginatedResponse, UserCreate, UserRead
from src.services._errors import pg_error_info


class UserService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = UserRepository(session)

    def create_user(self, payload: UserCreate) -> UserRead:
        try:
            user = self.users.create(
                username=payload.username,
                email=payload.email,
                role=payload.role,
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            sqlstate, constraint = pg_error_info(exc)
            if sqlstate == "23505":
                raise DuplicateEntityError(
                    "User with this username or email already exists",
                    details={"constraint": constraint} if constraint else {},
                ) from exc
            raise
        except Exception:
            self.session.rollback()
            raise

        return UserRead.model_validate(user)

    def list_users(self, *, limit: int = 50, offset: int = 0) -> PaginatedResponse[UserRead]:
        users, total = self.users.list_active(limit=limit, offset=offset)
        return PaginatedResponse[UserRead](
            items=[UserRead.model_validate(u) for u in users],
            total=total,
            limit=limit,
            offset=offset,
        )