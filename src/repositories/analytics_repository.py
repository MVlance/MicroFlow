from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_LEADERBOARD_DESC_SQL = text(
    """
    WITH run_best_metrics AS (
        SELECT
            e.id AS experiment_id,
            e.name AS experiment_name,
            r.id AS run_id,
            r.name AS run_name,
            u.username AS author_username,
            rm.metric_key,
            MAX(rm.metric_value) AS best_metric_value
        FROM projects p
        JOIN experiments e ON e.project_id = p.id
        JOIN runs r ON r.experiment_id = e.id
        JOIN run_metrics rm ON rm.run_id = r.id
        JOIN users u ON u.id = r.author_id
        WHERE p.id = :project_id
          AND p.deleted_at IS NULL
          AND e.deleted_at IS NULL
          AND r.status = 'completed'
          AND rm.metric_key = :metric_key
        GROUP BY e.id, e.name, r.id, r.name, u.username, rm.metric_key
    ),
    ranked_runs AS (
        SELECT
            experiment_id,
            experiment_name,
            run_id,
            run_name,
            author_username,
            metric_key,
            best_metric_value,
            DENSE_RANK() OVER (
                PARTITION BY experiment_id
                ORDER BY best_metric_value DESC
            ) AS rank_in_experiment
        FROM run_best_metrics
    )
    SELECT
        experiment_id,
        experiment_name,
        run_id,
        run_name,
        author_username,
        metric_key,
        best_metric_value,
        rank_in_experiment
    FROM ranked_runs
    WHERE rank_in_experiment <= :top_n
    ORDER BY experiment_id ASC, rank_in_experiment ASC, run_id ASC
    """,
)

_LEADERBOARD_ASC_SQL = text(
    """
    WITH run_best_metrics AS (
        SELECT
            e.id AS experiment_id,
            e.name AS experiment_name,
            r.id AS run_id,
            r.name AS run_name,
            u.username AS author_username,
            rm.metric_key,
            MIN(rm.metric_value) AS best_metric_value
        FROM projects p
        JOIN experiments e ON e.project_id = p.id
        JOIN runs r ON r.experiment_id = e.id
        JOIN run_metrics rm ON rm.run_id = r.id
        JOIN users u ON u.id = r.author_id
        WHERE p.id = :project_id
          AND p.deleted_at IS NULL
          AND e.deleted_at IS NULL
          AND r.status = 'completed'
          AND rm.metric_key = :metric_key
        GROUP BY e.id, e.name, r.id, r.name, u.username, rm.metric_key
    ),
    ranked_runs AS (
        SELECT
            experiment_id,
            experiment_name,
            run_id,
            run_name,
            author_username,
            metric_key,
            best_metric_value,
            DENSE_RANK() OVER (
                PARTITION BY experiment_id
                ORDER BY best_metric_value ASC
            ) AS rank_in_experiment
        FROM run_best_metrics
    )
    SELECT
        experiment_id,
        experiment_name,
        run_id,
        run_name,
        author_username,
        metric_key,
        best_metric_value,
        rank_in_experiment
    FROM ranked_runs
    WHERE rank_in_experiment <= :top_n
    ORDER BY experiment_id ASC, rank_in_experiment ASC, run_id ASC
    """,
)

_METRIC_PROGRESS_SQL = text(
    """
    WITH run_final_metrics AS (
        SELECT DISTINCT ON (r.id)
            r.id AS run_id,
            r.name AS run_name,
            r.started_at,
            rm.step AS final_step,
            rm.metric_value
        FROM experiments e
        JOIN projects p ON p.id = e.project_id
        JOIN runs r ON r.experiment_id = e.id
        JOIN run_metrics rm ON rm.run_id = r.id
        WHERE e.id = :experiment_id
          AND e.deleted_at IS NULL
          AND p.deleted_at IS NULL
          AND r.status = 'completed'
          AND rm.metric_key = :metric_key
        ORDER BY r.id, rm.step DESC
    )
    SELECT
        run_id,
        run_name,
        started_at,
        final_step,
        metric_value,
        LAG(metric_value) OVER (ORDER BY started_at ASC, run_id ASC) AS previous_value,
        metric_value - LAG(metric_value) OVER (ORDER BY started_at ASC, run_id ASC) AS delta_from_prev,
        AVG(metric_value) OVER (
            ORDER BY started_at ASC, run_id ASC
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_avg_3
    FROM run_final_metrics
    ORDER BY started_at ASC, run_id ASC
    """,
)

# preaggregate deployments are in a separate cte so joining model_versions never inflates run counts or durations.
_PROJECTS_PERFORMANCE_SQL = text(
    """
    WITH project_deployments AS (
        SELECT
            rm.project_id,
            COUNT(mv.id) FILTER (WHERE mv.stage = 'production') AS prod_models_count,
            COUNT(mv.id) AS total_model_versions
        FROM registered_models rm
        LEFT JOIN model_versions mv ON mv.registered_model_id = rm.id
        GROUP BY rm.project_id
    )
    SELECT
        p.id AS project_id,
        p.name AS project_name,
        u.username AS owner_username,
        COUNT(r.id) AS total_runs,
        COUNT(*) FILTER (WHERE r.status = 'completed') AS completed_runs,
        COUNT(*) FILTER (WHERE r.status = 'failed') AS failed_runs,
        ROUND(
            (COUNT(*) FILTER (WHERE r.status = 'completed')::numeric / NULLIF(COUNT(r.id), 0)) * 100,
            2
        )::double precision AS success_rate_pct,
        COALESCE(SUM(r.duration_sec), 0)::double precision AS total_duration_sec,
        ROUND(COALESCE(AVG(r.duration_sec), 0)::numeric, 2)::double precision AS avg_duration_sec,
        COALESCE(pd.prod_models_count, 0) AS prod_models_count,
        COALESCE(pd.total_model_versions, 0) AS total_model_versions
    FROM projects p
    JOIN users u ON u.id = p.owner_id
    JOIN experiments e ON e.project_id = p.id
    JOIN runs r ON r.experiment_id = e.id
    LEFT JOIN project_deployments pd ON pd.project_id = p.id
    WHERE p.deleted_at IS NULL
      AND e.deleted_at IS NULL
    GROUP BY p.id, p.name, u.username, pd.prod_models_count, pd.total_model_versions
    HAVING COUNT(r.id) >= :min_runs
    ORDER BY success_rate_pct DESC, total_runs DESC, p.id ASC
    """,
)


class AnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_experiment_leaderboard(
        self,
        project_id: int,
        metric_key: str,
        *,
        higher_is_better: bool = True,
        top_n: int = 3,
    ) -> list[dict[str, Any]]:
        query = _LEADERBOARD_DESC_SQL if higher_is_better else _LEADERBOARD_ASC_SQL
        rows = self.session.execute(
            query,
            {"project_id": project_id, "metric_key": metric_key, "top_n": top_n},
        ).mappings().all()
        return [dict(row) for row in rows]

    def get_metric_progress(
        self,
        experiment_id: int,
        metric_key: str,
    ) -> list[dict[str, Any]]:
        rows = self.session.execute(
            _METRIC_PROGRESS_SQL,
            {"experiment_id": experiment_id, "metric_key": metric_key},
        ).mappings().all()
        return [dict(row) for row in rows]

    def get_projects_performance_summary(
        self,
        *,
        min_runs: int = 3,
    ) -> list[dict[str, Any]]:
        rows = self.session.execute(
            _PROJECTS_PERFORMANCE_SQL,
            {"min_runs": min_runs},
        ).mappings().all()
        return [dict(row) for row in rows]
