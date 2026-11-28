from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base

if TYPE_CHECKING:
    from src.models.project import Project
    from src.models.run import Run


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(username)) > 0", name="chk_users_username_not_blank"),
        CheckConstraint("POSITION('@' IN email) > 1", name="chk_users_email_has_at"),
        CheckConstraint("role IN ('admin', 'ml_engineer', 'viewer')", name="chk_users_role"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ml_engineer",
        server_default="ml_engineer",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    projects: Mapped[list[Project]] = relationship(back_populates="owner", passive_deletes=True)
    runs: Mapped[list[Run]] = relationship(back_populates="author", passive_deletes=True)
