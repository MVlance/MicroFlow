from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base

if TYPE_CHECKING:
    from src.models.project import Project
    from src.models.run import Run


class RegisteredModel(Base):
    __tablename__ = "registered_models"
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="chk_registered_models_name_not_blank"),
        UniqueConstraint("project_id", "name", name="uq_registered_models_project_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    project: Mapped[Project] = relationship(back_populates="registered_models")
    versions: Mapped[list[ModelVersion]] = relationship(
        back_populates="registered_model",
        passive_deletes=True,
    )


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        CheckConstraint("version > 0", name="chk_model_versions_version_positive"),
        CheckConstraint(
            "stage IN ('none', 'staging', 'production', 'archived')",
            name="chk_model_versions_stage",
        ),
        CheckConstraint(
            "LENGTH(TRIM(artifact_uri)) > 0",
            name="chk_model_versions_artifact_not_blank",
        ),
        UniqueConstraint(
            "registered_model_id",
            "version",
            name="uq_model_versions_model_version",
        ),
        Index(
            "uq_single_prod_version",
            "registered_model_id",
            unique=True,
            postgresql_where=text("stage = 'production'"),
        ),
        Index("idx_model_versions_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    registered_model_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("registered_models.id", ondelete="CASCADE"),
        nullable=False,
    )
    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    stage: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="none",
        server_default="none",
    )
    artifact_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    registered_model: Mapped[RegisteredModel] = relationship(back_populates="versions")
    run: Mapped[Run] = relationship(back_populates="model_versions")
