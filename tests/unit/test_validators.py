from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from src.exceptions import (
    InvalidMetricValueError,
    InvalidParamError,
    InvalidTimestampError,
)
from src.services.validators import (
    validate_run_metrics,
    validate_run_params,
    validate_run_timestamps,
)


def test_validate_run_timestamps_computes_duration_when_omitted() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=125.5)

    assert validate_run_timestamps(started, ended, None) == pytest.approx(125.5)


def test_validate_run_timestamps_allows_equal_bounds() -> None:
    ts = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)

    assert validate_run_timestamps(ts, ts, None) == 0.0


def test_validate_run_timestamps_keeps_explicit_duration() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=10)

    assert validate_run_timestamps(started, ended, 0.0) == 0.0
    assert validate_run_timestamps(started, ended, 42.25) == 42.25


def test_validate_run_timestamps_returns_none_for_running_run() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)

    assert validate_run_timestamps(started, None, None) is None


def test_validate_run_timestamps_rejects_ended_before_started() -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    ended = started - timedelta(seconds=1)

    with pytest.raises(InvalidTimestampError):
        validate_run_timestamps(started, ended, None)


def test_validate_run_timestamps_rejects_mixed_timezone_awareness() -> None:
    aware = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    naive = datetime(2026, 10, 1, 10, 5, 0)

    with pytest.raises(InvalidTimestampError):
        validate_run_timestamps(aware, naive, None)


@pytest.mark.parametrize(
    "bad_duration",
    [-0.01, -10.0, float("nan"), float("inf"), float("-inf"), True],
)
def test_validate_run_timestamps_rejects_invalid_duration(bad_duration: float) -> None:
    started = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    ended = started + timedelta(seconds=30)

    with pytest.raises(InvalidTimestampError):
        validate_run_timestamps(started, ended, bad_duration)


def test_validate_run_params_accepts_distinct_keys() -> None:
    params = [
        SimpleNamespace(param_key="learning_rate", param_value="0.03"),
        SimpleNamespace(param_key="max_depth", param_value="7"),
    ]
    validate_run_params([])
    validate_run_params(params)


@pytest.mark.parametrize("blank_key", ["", "   ", "\t\n"])
def test_validate_run_params_rejects_blank_key(blank_key: str) -> None:
    params = [SimpleNamespace(param_key=blank_key, param_value="1")]

    with pytest.raises(InvalidParamError):
        validate_run_params(params)


def test_validate_run_params_rejects_duplicate_keys_after_strip() -> None:
    params = [
        SimpleNamespace(param_key="lr", param_value="0.01"),
        SimpleNamespace(param_key=" lr ", param_value="0.02"),
    ]

    with pytest.raises(InvalidParamError) as exc_info:
        validate_run_params(params)
    assert exc_info.value.details == {"param_key": "lr"}


def test_validate_run_metrics_accepts_multi_step_and_negative_finite_values() -> None:
    metrics = [
        SimpleNamespace(metric_key="log_likelihood", metric_value=-2.45, step=0),
        SimpleNamespace(metric_key="log_likelihood", metric_value=-1.92, step=1),
        SimpleNamespace(metric_key="pr_auc", metric_value=0.87, step=0),
    ]
    validate_run_metrics([])
    validate_run_metrics(metrics)


@pytest.mark.parametrize("blank_key", ["", "   "])
def test_validate_run_metrics_rejects_blank_key(blank_key: str) -> None:
    metrics = [SimpleNamespace(metric_key=blank_key, metric_value=0.5, step=0)]

    with pytest.raises(InvalidMetricValueError):
        validate_run_metrics(metrics)


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf"), False])
def test_validate_run_metrics_rejects_non_finite_value(bad_value: float) -> None:
    metrics = [SimpleNamespace(metric_key="val_loss", metric_value=bad_value, step=1)]

    with pytest.raises(InvalidMetricValueError):
        validate_run_metrics(metrics)


@pytest.mark.parametrize("bad_step", [-1, -100, True])
def test_validate_run_metrics_rejects_invalid_step(bad_step: int) -> None:
    metrics = [SimpleNamespace(metric_key="pr_auc", metric_value=0.8, step=bad_step)]

    with pytest.raises(InvalidMetricValueError):
        validate_run_metrics(metrics)


def test_validate_run_metrics_rejects_duplicate_key_and_step() -> None:
    metrics = [
        SimpleNamespace(metric_key="pr_auc", metric_value=0.81, step=2),
        SimpleNamespace(metric_key=" pr_auc ", metric_value=0.82, step=2),
    ]

    with pytest.raises(InvalidMetricValueError) as exc_info:
        validate_run_metrics(metrics)
    assert exc_info.value.details == {"metric_key": "pr_auc", "step": 2}
