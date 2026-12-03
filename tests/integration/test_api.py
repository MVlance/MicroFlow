from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_end_to_end_api_workflow_and_error_responses(client: TestClient) -> None:
    user_resp = client.post(
        "/api/v1/users",
        json={"username": "taras.m", "email": "taras@mlops.test", "role": "ml_engineer"},
    )
    assert user_resp.status_code == 201
    user_id = user_resp.json()["id"]

    dup_user = client.post(
        "/api/v1/users",
        json={"username": "taras.m", "email": "other@mlops.test"},
    )
    assert dup_user.status_code == 409
    assert dup_user.json()["error"]["code"] == "duplicate_entity"

    bad_user = client.post(
        "/api/v1/users",
        json={"username": "   ", "email": "invalid"},
    )
    assert bad_user.status_code == 422
    assert bad_user.json()["error"]["code"] == "request_validation_error"
    assert isinstance(bad_user.json()["error"]["details"]["errors"], list)

    users_list = client.get("/api/v1/users")
    assert users_list.status_code == 200
    assert users_list.json()["total"] == 1

    proj_resp = client.post(
        "/api/v1/projects",
        json={
            "name": "ticket-routing",
            "description": "Multilingual intent classifier",
            "owner_id": user_id,
        },
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    projects_list = client.get("/api/v1/projects", params={"owner_id": user_id, "search": "ticket"})
    assert projects_list.status_code == 200
    assert projects_list.json()["total"] == 1

    exp_resp = client.post(
        f"/api/v1/projects/{project_id}/experiments",
        json={"name": "xlmr-lora", "hypothesis": "Rank 16 improves macro F1"},
    )
    assert exp_resp.status_code == 201
    experiment_id = exp_resp.json()["id"]

    exps_list = client.get(
        f"/api/v1/projects/{project_id}/experiments",
        params={"search": "lora", "sort_by": "name", "sort_order": "asc"},
    )
    assert exps_list.status_code == 200
    assert exps_list.json()["total"] == 1
    assert exps_list.json()["items"][0]["owner_username"] == "taras.m"

    run_ids: list[int] = []
    version_ids: list[int] = []
    scores = [0.78, 0.82, 0.86]
    for idx, score in enumerate(scores, start=1):
        payload: dict[str, object] = {
            "experiment_id": experiment_id,
            "author_id": user_id,
            "name": f"xlmr-run-{idx}",
            "started_at": f"2026-10-0{idx}T10:00:00Z",
            "ended_at": f"2026-10-0{idx}T10:05:00Z",
            "params": [{"param_key": "lora_rank", "param_value": str(idx * 4)}],
            "metrics": [
                {"metric_key": "f1_macro", "metric_value": score - 0.05, "step": 1},
                {"metric_key": "f1_macro", "metric_value": score, "step": 2},
            ],
        }
        if idx in {1, 2}:
            payload["register_model"] = {
                "name": "router-xlmr",
                "artifact_uri": f"s3://ml/router/v{idx}/model.bin",
            }
        run_resp = client.post("/api/v1/runs/log-completed", json=payload)
        assert run_resp.status_code == 201
        body = run_resp.json()
        run_ids.append(body["id"])
        if body["model_versions"]:
            version_ids.append(body["model_versions"][0]["id"])

    run_detail = client.get(f"/api/v1/runs/{run_ids[0]}")
    assert run_detail.status_code == 200
    assert run_detail.json()["author_username"] == "taras.m"
    assert len(run_detail.json()["params"]) == 1
    assert len(run_detail.json()["metrics"]) == 2

    runs_list = client.get(
        f"/api/v1/experiments/{experiment_id}/runs",
        params={"status": "completed", "min_duration_sec": 200, "sort_by": "started_at", "sort_order": "asc"},
    )
    assert runs_list.status_code == 200
    assert runs_list.json()["total"] == 3

    models_before = client.get(f"/api/v1/projects/{project_id}/models")
    assert models_before.status_code == 200
    assert models_before.json()["items"][0]["production_version"] is None

    invalid_jump = client.patch(
        f"/api/v1/model-versions/{version_ids[0]}/stage",
        json={"target_stage": "production"},
    )
    assert invalid_jump.status_code == 409
    assert invalid_jump.json()["error"]["code"] == "invalid_stage_transition"

    assert client.patch(
        f"/api/v1/model-versions/{version_ids[0]}/stage",
        json={"target_stage": "staging"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/model-versions/{version_ids[0]}/stage",
        json={"target_stage": "production"},
    ).status_code == 200

    assert client.patch(
        f"/api/v1/model-versions/{version_ids[1]}/stage",
        json={"target_stage": "staging"},
    ).status_code == 200
    swap_resp = client.patch(
        f"/api/v1/model-versions/{version_ids[1]}/stage",
        json={"target_stage": "production"},
    )
    assert swap_resp.status_code == 200
    assert swap_resp.json()["archived_previous_version_id"] == version_ids[0]

    models_after = client.get(f"/api/v1/projects/{project_id}/models")
    assert models_after.status_code == 200
    assert models_after.json()["items"][0]["production_version"] == 2

    leaderboard = client.get(
        f"/api/v1/analytics/projects/{project_id}/leaderboard",
        params={"metric_key": "f1_macro", "top_n": 2},
    )
    assert leaderboard.status_code == 200
    assert [row["run_name"] for row in leaderboard.json()] == ["xlmr-run-3", "xlmr-run-2"]

    progress = client.get(
        f"/api/v1/analytics/experiments/{experiment_id}/progress",
        params={"metric_key": "f1_macro"},
    )
    assert progress.status_code == 200
    assert len(progress.json()) == 3
    assert progress.json()[0]["previous_value"] is None

    perf = client.get("/api/v1/analytics/projects/performance", params={"min_runs": 3})
    assert perf.status_code == 200
    assert len(perf.json()) == 1
    assert perf.json()[0]["prod_models_count"] == 1
    assert perf.json()[0]["total_runs"] == 3

    delete_linked = client.delete(f"/api/v1/runs/{run_ids[0]}")
    assert delete_linked.status_code == 409
    assert delete_linked.json()["error"]["code"] == "run_linked_to_model"

    delete_unlinked = client.delete(f"/api/v1/runs/{run_ids[2]}")
    assert delete_unlinked.status_code == 204

    missing_run = client.get(f"/api/v1/runs/{run_ids[2]}")
    assert missing_run.status_code == 404
    assert missing_run.json()["error"]["code"] == "run_not_found"

    assert client.delete(f"/api/v1/experiments/{experiment_id}").status_code == 204
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
    not_found_proj = client.get(f"/api/v1/projects/{project_id}/experiments")
    assert not_found_proj.status_code == 404
    assert not_found_proj.json()["error"]["code"] == "project_not_found"
