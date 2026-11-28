from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base

if TYPE_CHECKING:
    from src.models.experiment import Experiment
    from src.models.model_registry import ModelVersion
    from src.models.user import User


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="chk_runs_name_not_blank"),
        CheckConstraint(
            "status IN ('running', 'completed', 'failed', 'killed')",
            name="chk_runs_status",
        ),
        CheckConstraint(
            "duration_sec >= 0 "
            "AND duration_sec <> 'NaN'::double precision "
            "AND duration_sec <> 'Infinity'::double precision",
            name="chk_runs_duration_finite",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="chk_runs_ended_after_started",
        ),
        Index("idx_runs_experiment_status", "experiment_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    duration_sec: Mapped[float | None] = mapped_column(Double, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    experiment: Mapped[Experiment] = relationship(back_populates="runs")
    author: Mapped[User] = relationship(back_populates="runs")
    params: Mapped[list[RunParam]] = relationship(
        back_populates="run",
        passive_deletes=True,
    )
    metrics: Mapped[list[RunMetric]] = relationship(
        back_populates="run",
        passive_deletes=True,
    )
    model_versions: Mapped[list[ModelVersion]] = relationship(
        back_populates="run",
        passive_deletes=True,
    )


class RunParam(Base):
    __tablename__ = "run_params"
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(param_key)) > 0", name="chk_run_params_key_not_blank"),
        UniqueConstraint("run_id", "param_key", name="uq_run_params_run_key"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    param_key: Mapped[str] = mapped_column(String(128), nullable=False)
    param_value: Mapped[str] = mapped_column(String(512), nullable=False)

    run: Mapped[Run] = relationship(back_populates="params")


class RunMetric(Base):
    __tablename__ = "run_metrics"
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(metric_key)) > 0", name="chk_run_metrics_key_not_blank"),
        CheckConstraint(
            "metric_value <> 'NaN'::double precision "
            "AND metric_value <> 'Infinity'::double precision "
            "AND metric_value <> '-Infinity'::double precision",
            name="chk_run_metrics_value_finite",
        ),
        CheckConstraint("step >= 0", name="chk_run_metrics_step_non_negative"),
        UniqueConstraint("run_id", "metric_key", "step", name="uq_run_metrics_run_key_step"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    metric_key: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[float] = mapped_column(Double, nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    run: Mapped[Run] = relationship(back_populates="metrics")


Index("idx_run_metrics_key_value", RunMetric.metric_key, RunMetric.metric_value.desc())
