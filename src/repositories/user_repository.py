from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, username: str, email: str, role: str = "ml_engineer") -> User:
        user = User(username=username, email=email, role=role)
        self.session.add(user)
        self.session.flush()
        return user

    def get_by_id(self, user_id: int, *, include_deleted: bool = False) -> User | None:
        stmt = select(User).where(User.id == user_id)
        if not include_deleted:
            stmt = stmt.where(User.deleted_at.is_(None))
        return self.session.scalar(stmt)

    def list_active(self, *, limit: int = 50, offset: int = 0) -> tuple[list[User], int]:
        base_filter = User.deleted_at.is_(None)
        total = self.session.scalar(
            select(func.count(User.id)).where(base_filter),
        ) or 0
        items = list(
            self.session.scalars(
                select(User)
                .where(base_filter)
                .order_by(User.id.asc())
                .limit(limit)
                .offset(offset),
            ).all(),
        )
        return items, total
