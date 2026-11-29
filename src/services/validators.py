from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from src.exceptions import (
    InvalidMetricValueError,
    InvalidParamError,
    InvalidStageTransitionError,
    InvalidTimestampError,
)

ALLOWED_STAGE_TRANSITIONS: dict[str, set[str]] = {
    "none": {"staging", "archived"},
    "staging": {"production", "archived"},
    "production": {"archived"},
    "archived": set(),
}


class _ParamLike(Protocol):
    param_key: str
    param_value: str


class _MetricLike(Protocol):
    metric_key: str
    metric_value: float
    step: int


def validate_stage_transition(current_stage: str, target_stage: str) -> None:
    allowed = ALLOWED_STAGE_TRANSITIONS.get(current_stage)
    if allowed is None or target_stage not in allowed:
        raise InvalidStageTransitionError(
            f"Cannot transition model version from '{current_stage}' to '{target_stage}'",
            details={"current_stage": current_stage, "target_stage": target_stage},
        )


def validate_run_timestamps(
    started_at: datetime,
    ended_at: datetime | None,
    duration_sec: float | None,
) -> float | None:
    if ended_at is not None:
        if (started_at.tzinfo is None) != (ended_at.tzinfo is None):
            raise InvalidTimestampError(
                "started_at and ended_at must both be timezone-aware or both naive",
            )
        if ended_at < started_at:
            raise InvalidTimestampError(
                "ended_at cannot be earlier than started_at",
                details={
                    "started_at": started_at.isoformat(),
                    "ended_at": ended_at.isoformat(),
                },
            )

    if duration_sec is not None:
        if isinstance(duration_sec, bool) or not math.isfinite(duration_sec) or duration_sec < 0:
            raise InvalidTimestampError(
                "duration_sec must be a finite non-negative number",
                details={"duration_sec": str(duration_sec)},
            )
        return float(duration_sec)

    if ended_at is not None:
        return (ended_at - started_at).total_seconds()

    return None


def validate_run_params(params: Sequence[_ParamLike]) -> None:
    seen_keys: set[str] = set()
    for item in params:
        key = item.param_key.strip()
        if not key:
            raise InvalidParamError("param_key must not be blank")
        if key in seen_keys:
            raise InvalidParamError(
                f"Duplicate param_key '{key}' in run payload",
                details={"param_key": key},
            )
        seen_keys.add(key)


def validate_run_metrics(metrics: Sequence[_MetricLike]) -> None:
    seen_points: set[tuple[str, int]] = set()
    for item in metrics:
        key = item.metric_key.strip()
        if not key:
            raise InvalidMetricValueError("metric_key must not be blank")
        if isinstance(item.metric_value, bool) or not math.isfinite(item.metric_value):
            raise InvalidMetricValueError(
                f"Metric '{key}' has non-finite value: {item.metric_value}",
                details={"metric_key": key, "metric_value": str(item.metric_value)},
            )
        if isinstance(item.step, bool) or item.step < 0:
            raise InvalidMetricValueError(
                f"Metric '{key}' has negative step: {item.step}",
                details={"metric_key": key, "step": item.step},
            )
        point = (key, item.step)
        if point in seen_points:
            raise InvalidMetricValueError(
                f"Duplicate metric '{key}' at step {item.step} in run payload",
                details={"metric_key": key, "step": item.step},
            )
        seen_points.add(point)
