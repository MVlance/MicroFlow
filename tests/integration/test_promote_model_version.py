from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from src.exceptions import (
    InvalidStageTransitionError,
    ModelVersionNotFoundError,
    RunNotEligibleForPromotionError,
)
from src.models import Experiment, ModelVersion, Project, RegisteredModel, Run, User
from src.services import ModelRegistryService


def test_promote_model_version_lifecycle_and_atomic_production_swap(
    db_session: Session,
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    user = create_user()
    project = create_project(owner=user)
    exp = create_experiment(project=project)
    model = create_registered_model(project=project, name="fraud-scorer")

    r1 = create_run(experiment=exp, author=user, status="completed")
    r2 = create_run(experiment=exp, author=user, status="completed")
    v1 = create_model_version(registered_model=model, run=r1, version=1, stage="none")
    v2 = create_model_version(registered_model=model, run=r2, version=2, stage="none")

    service = ModelRegistryService(db_session)

    res_v1_staging = service.promote_model_version(v1.id, "staging")
    assert res_v1_staging.version.stage == "staging"
    assert res_v1_staging.archived_previous_version_id is None

    res_v1_prod = service.promote_model_version(v1.id, "production")
    assert res_v1_prod.version.stage == "production"
    assert res_v1_prod.archived_previous_version_id is None

    service.promote_model_version(v2.id, "staging")
    res_v2_prod = service.promote_model_version(v2.id, "production")
    assert res_v2_prod.version.stage == "production"
    assert res_v2_prod.archived_previous_version_id == v1.id

    db_session.expire_all()
    refreshed_v1 = db_session.get(ModelVersion, v1.id)
    refreshed_v2 = db_session.get(ModelVersion, v2.id)
    assert refreshed_v1 is not None and refreshed_v1.stage == "archived"
    assert refreshed_v2 is not None and refreshed_v2.stage == "production"

    res_v2_archived = service.promote_model_version(v2.id, "archived")
    assert res_v2_archived.version.stage == "archived"


def test_promote_model_version_rejects_invalid_transitions_and_missing_version(
    db_session: Session,
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    model = create_registered_model()
    run = create_run(status="completed")
    v_none = create_model_version(registered_model=model, run=run, version=1, stage="none")
    v_prod = create_model_version(registered_model=model, run=run, version=2, stage="production")
    v_arch = create_model_version(registered_model=model, run=run, version=3, stage="archived")

    service = ModelRegistryService(db_session)

    with pytest.raises(ModelVersionNotFoundError):
        service.promote_model_version(999999, "staging")

    with pytest.raises(InvalidStageTransitionError):
        service.promote_model_version(v_none.id, "production")

    with pytest.raises(InvalidStageTransitionError):
        service.promote_model_version(v_prod.id, "staging")

    with pytest.raises(InvalidStageTransitionError):
        service.promote_model_version(v_arch.id, "staging")


@pytest.mark.parametrize("bad_status", ["failed", "running", "killed"])
def test_promote_model_version_blocks_non_completed_runs(
    db_session: Session,
    bad_status: str,
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    model = create_registered_model()
    bad_run = create_run(status=bad_status)
    v_none = create_model_version(registered_model=model, run=bad_run, version=1, stage="none")
    v_staging = create_model_version(registered_model=model, run=bad_run, version=2, stage="staging")

    service = ModelRegistryService(db_session)

    with pytest.raises(RunNotEligibleForPromotionError):
        service.promote_model_version(v_none.id, "staging")

    with pytest.raises(RunNotEligibleForPromotionError):
        service.promote_model_version(v_staging.id, "production")

    archived = service.promote_model_version(v_none.id, "archived")
    assert archived.version.stage == "archived"


def test_promote_model_version_concurrent_production_race_condition(
    session_factory: sessionmaker[Session],
    create_user: Callable[..., User],
    create_project: Callable[..., Project],
    create_experiment: Callable[..., Experiment],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    user = create_user()
    project = create_project(owner=user)
    exp = create_experiment(project=project)
    model = create_registered_model(project=project, name="race-model")

    r1 = create_run(experiment=exp, author=user, status="completed")
    r2 = create_run(experiment=exp, author=user, status="completed")
    r3 = create_run(experiment=exp, author=user, status="completed")

    v1 = create_model_version(registered_model=model, run=r1, version=1, stage="production")
    v2 = create_model_version(registered_model=model, run=r2, version=2, stage="staging")
    v3 = create_model_version(registered_model=model, run=r3, version=3, stage="staging")

    # Barrier forces both sessions to contend on SELECT ... FOR UPDATE at the same moment.
    barrier = Barrier(2)

    def _promote(version_id: int) -> tuple[int, int | None]:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            resp = ModelRegistryService(session).promote_model_version(version_id, "production")
            return resp.version.id, resp.archived_previous_version_id
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f2 = pool.submit(_promote, v2.id)
        f3 = pool.submit(_promote, v3.id)
        results = [f2.result(), f3.result()]

    assert len(results) == 2

    with session_factory() as verify_session:
        prod_count = verify_session.scalar(
            select(func.count(ModelVersion.id)).where(
                ModelVersion.registered_model_id == model.id,
                ModelVersion.stage == "production",
            )
        )
        assert prod_count == 1

        stages = {
            mv.id: mv.stage
            for mv in verify_session.scalars(
                select(ModelVersion).where(ModelVersion.registered_model_id == model.id)
            ).all()
        }
        assert stages[v1.id] == "archived"
        assert sorted([stages[v2.id], stages[v3.id]]) == ["archived", "production"]


def test_promote_same_version_concurrently_allows_only_one_transition(
    session_factory: sessionmaker[Session],
    create_run: Callable[..., Run],
    create_registered_model: Callable[..., RegisteredModel],
    create_model_version: Callable[..., ModelVersion],
) -> None:
    model = create_registered_model(name="same-version-race")
    run = create_run(status="completed")
    version = create_model_version(registered_model=model, run=run, version=1, stage="staging")
    barrier = Barrier(2)

    def _promote() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            ModelRegistryService(session).promote_model_version(version.id, "production")
            return "promoted"
        except InvalidStageTransitionError:
            return "rejected"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_promote)
        f2 = pool.submit(_promote)
        outcomes = sorted([f1.result(), f2.result()])

    assert outcomes == ["promoted", "rejected"]