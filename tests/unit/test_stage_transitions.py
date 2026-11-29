from __future__ import annotations

import pytest

from src.exceptions import InvalidStageTransitionError
from src.services.validators import ALLOWED_STAGE_TRANSITIONS, validate_stage_transition

ALL_STAGES = ("none", "staging", "production", "archived")

VALID_TRANSITIONS = [
    ("none", "staging"),
    ("none", "archived"),
    ("staging", "production"),
    ("staging", "archived"),
    ("production", "archived"),
]

INVALID_TRANSITIONS = [
    (src, dst)
    for src in ALL_STAGES
    for dst in ALL_STAGES
    if (src, dst) not in VALID_TRANSITIONS
]


@pytest.mark.parametrize(("current_stage", "target_stage"), VALID_TRANSITIONS)
def test_allowed_stage_transitions_succeed(current_stage: str, target_stage: str) -> None:
    validate_stage_transition(current_stage, target_stage)


@pytest.mark.parametrize(("current_stage", "target_stage"), INVALID_TRANSITIONS)
def test_disallowed_stage_transitions_raise(current_stage: str, target_stage: str) -> None:
    with pytest.raises(InvalidStageTransitionError) as exc_info:
        validate_stage_transition(current_stage, target_stage)

    assert exc_info.value.code == "invalid_stage_transition"
    assert exc_info.value.http_status == 409
    assert exc_info.value.details == {
        "current_stage": current_stage,
        "target_stage": target_stage,
    }


@pytest.mark.parametrize(
    ("current_stage", "target_stage"),
    [("unknown", "staging"), ("none", "canary"), ("", "production")],
)
def test_unknown_stages_are_rejected(current_stage: str, target_stage: str) -> None:
    with pytest.raises(InvalidStageTransitionError):
        validate_stage_transition(current_stage, target_stage)


def test_archived_stage_is_terminal() -> None:
    assert ALLOWED_STAGE_TRANSITIONS["archived"] == set()
