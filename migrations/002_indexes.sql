CREATE INDEX idx_runs_experiment_status
    ON runs (experiment_id, status);

CREATE INDEX idx_run_metrics_key_value
    ON run_metrics (metric_key, metric_value DESC);

CREATE INDEX idx_experiments_active
    ON experiments (project_id)
    WHERE deleted_at IS NULL;

-- Enforces at most one production version per registered model at the database level.
CREATE UNIQUE INDEX uq_single_prod_version
    ON model_versions (registered_model_id)
    WHERE stage = 'production';

-- Speeds up ON DELETE RESTRICT checks when deleting runs.
CREATE INDEX idx_model_versions_run_id
    ON model_versions (run_id);

-- Allows reusing project and experiment names after soft delete.
CREATE UNIQUE INDEX uq_projects_active_name
    ON projects (name)
    WHERE deleted_at IS NULL;

CREATE UNIQUE INDEX uq_experiments_active_project_name
    ON experiments (project_id, name)
    WHERE deleted_at IS NULL;
