BEGIN;

INSERT INTO users (id, username, email, role, created_at) VALUES
    (1, 'dmytro.k', 'dmytro.koval@mlops.internal', 'admin', '2026-09-01T09:00:00Z'),
    (2, 'olena.s', 'olena.savchenko@mlops.internal', 'ml_engineer', '2026-09-03T11:15:00Z'),
    (3, 'taras.m', 'taras.melnyk@mlops.internal', 'ml_engineer', '2026-09-05T14:30:00Z');

INSERT INTO projects (id, name, description, owner_id, created_at) VALUES
    (1, 'card-fraud-scoring', 'Near-real-time card transaction fraud risk scoring models', 1, '2026-09-10T10:00:00Z'),
    (2, 'support-ticket-routing', 'Multilingual customer ticket queue classification', 2, '2026-09-12T12:20:00Z'),
    (3, 'hub-demand-forecast', 'Weekly SKU demand forecasting across regional warehouses', 3, '2026-09-15T08:45:00Z');

INSERT INTO experiments (id, project_id, name, hypothesis, created_at) VALUES
    (1, 1, 'lgbm-velocity-lags', 'Adding 7d and 30d merchant velocity aggregates improves PR-AUC on night bursts', '2026-09-18T09:00:00Z'),
    (2, 1, 'catboost-class-weights', 'Focal-like class weighting reduces false positives on low-ticket merchants', '2026-09-25T10:30:00Z'),
    (3, 2, 'xlmr-lora-queues', 'LoRA rank 8-16 on XLM-RoBERTa improves macro F1 on rare billing queues', '2026-09-20T11:00:00Z'),
    (4, 2, 'tfidf-linear-latency', 'Char n-gram TF-IDF with calibrated linear SVM fits under 8ms p99 budget', '2026-09-28T15:00:00Z'),
    (5, 3, 'tft-holiday-calendar', 'Regional holiday flags reduce sMAPE around peak promo weeks', '2026-09-22T08:00:00Z'),
    (6, 3, 'xgb-quantile-p90', 'Separate P90 quantile objective lowers stockout rate on fast-moving SKUs', '2026-10-02T13:10:00Z');

INSERT INTO runs (id, experiment_id, author_id, name, status, duration_sec, started_at, ended_at) VALUES
    -- Experiment 1: lgbm-velocity-lags (7 runs: 5 completed, 1 failed, 1 running)
    (1, 1, 1, 'lgbm-base-d6-lr005', 'completed', 412.5, '2026-10-01T08:00:00Z', '2026-10-01T08:06:52.5Z'),
    (2, 1, 1, 'lgbm-lag7d-d6-lr005', 'completed', 468.0, '2026-10-02T09:10:00Z', '2026-10-02T09:17:48Z'),
    (3, 1, 2, 'lgbm-lag30d-d8-lr003', 'completed', 615.2, '2026-10-03T10:00:00Z', '2026-10-03T10:10:15.2Z'),
    (4, 1, 1, 'lgbm-lag30d-d7-sub08', 'completed', 540.0, '2026-10-04T11:20:00Z', '2026-10-04T11:29:00Z'),
    (5, 1, 2, 'lgbm-lag30d-d7-col07', 'completed', 528.4, '2026-10-05T14:00:00Z', '2026-10-05T14:08:48.4Z'),
    (6, 1, 1, 'lgbm-lag90d-oom', 'failed', 94.0, '2026-10-06T09:00:00Z', '2026-10-06T09:01:34Z'),
    (7, 1, 2, 'lgbm-lag30d-cv10-live', 'running', NULL, '2026-11-28T16:10:00Z', NULL),

    -- Experiment 2: catboost-class-weights (6 runs: 5 completed, 1 failed)
    (8, 2, 1, 'cb-default-w1', 'completed', 780.0, '2026-10-07T08:30:00Z', '2026-10-07T08:43:00Z'),
    (9, 2, 1, 'cb-w5-d6-iter1200', 'completed', 845.5, '2026-10-08T10:00:00Z', '2026-10-08T10:14:05.5Z'),
    (10, 2, 2, 'cb-w10-d6-iter1500', 'completed', 960.0, '2026-10-09T11:15:00Z', '2026-10-09T11:31:00Z'),
    (11, 2, 2, 'cb-w12-d7-l2reg5', 'completed', 1082.0, '2026-10-10T13:00:00Z', '2026-10-10T13:18:02Z'),
    (12, 2, 1, 'cb-w8-d7-l2reg3', 'completed', 995.0, '2026-10-11T15:30:00Z', '2026-10-11T15:46:35Z'),
    (13, 2, 1, 'cb-gpu-driver-err', 'failed', 42.0, '2026-10-12T09:20:00Z', '2026-10-12T09:20:42Z'),

    -- Experiment 3: xlmr-lora-queues (6 runs: 4 completed, 1 failed, 1 running)
    (14, 3, 2, 'xlmr-r4-lr2e4-ep3', 'completed', 1840.0, '2026-10-02T12:00:00Z', '2026-10-02T12:30:40Z'),
    (15, 3, 2, 'xlmr-r8-lr1e4-ep4', 'completed', 2210.0, '2026-10-04T13:00:00Z', '2026-10-04T13:36:50Z'),
    (16, 3, 3, 'xlmr-r16-lr1e4-ep4', 'completed', 2690.5, '2026-10-06T14:30:00Z', '2026-10-06T15:14:50.5Z'),
    (17, 3, 2, 'xlmr-r16-lr8e5-ep5', 'completed', 3120.0, '2026-10-08T16:00:00Z', '2026-10-08T16:52:00Z'),
    (18, 3, 3, 'xlmr-r32-cuda-oom', 'failed', 185.0, '2026-10-09T17:00:00Z', '2026-10-09T17:03:05Z'),
    (19, 3, 2, 'xlmr-r16-focal-live', 'running', NULL, '2026-11-28T15:40:00Z', NULL),

    -- Experiment 4: tfidf-linear-latency (5 runs: 5 completed)
    (20, 4, 2, 'tfidf-word12-logreg', 'completed', 38.5, '2026-10-10T09:00:00Z', '2026-10-10T09:00:38.5Z'),
    (21, 4, 2, 'tfidf-char35-logreg', 'completed', 54.0, '2026-10-11T09:30:00Z', '2026-10-11T09:30:54Z'),
    (22, 4, 3, 'tfidf-char35-svm-c1', 'completed', 61.2, '2026-10-12T10:15:00Z', '2026-10-12T10:16:01.2Z'),
    (23, 4, 2, 'tfidf-char35-svm-c05', 'completed', 58.8, '2026-10-13T11:00:00Z', '2026-10-13T11:00:58.8Z'),
    (24, 4, 3, 'tfidf-union-svm-c07', 'completed', 74.0, '2026-10-14T11:45:00Z', '2026-10-14T11:46:14Z'),

    -- Experiment 5: tft-holiday-calendar (6 runs: 4 completed, 1 failed, 1 killed)
    (25, 5, 3, 'tft-h16-no-hol', 'completed', 1420.0, '2026-10-03T07:00:00Z', '2026-10-03T07:23:40Z'),
    (26, 5, 3, 'tft-h16-hol-v1', 'completed', 1510.0, '2026-10-05T07:30:00Z', '2026-10-05T07:55:10Z'),
    (27, 5, 1, 'tft-h32-hol-v1', 'completed', 1980.0, '2026-10-07T08:00:00Z', '2026-10-07T08:33:00Z'),
    (28, 5, 3, 'tft-h32-hol-v2-drop02', 'completed', 2045.0, '2026-10-09T08:45:00Z', '2026-10-09T09:19:05Z'),
    (29, 5, 3, 'tft-h64-nan-grad', 'failed', 310.0, '2026-10-10T09:00:00Z', '2026-10-10T09:05:10Z'),
    (30, 5, 1, 'tft-h64-manual-stop', 'killed', 620.0, '2026-10-11T10:00:00Z', '2026-10-11T10:10:20Z'),

    -- Experiment 6: xgb-quantile-p90 (6 runs: 5 completed, 1 running)
    (31, 6, 3, 'xgb-p90-d5-lr005', 'completed', 295.0, '2026-10-12T08:00:00Z', '2026-10-12T08:04:55Z'),
    (32, 6, 3, 'xgb-p90-d6-lr005', 'completed', 340.0, '2026-10-13T08:30:00Z', '2026-10-13T08:35:40Z'),
    (33, 6, 3, 'xgb-p90-d6-lr003', 'completed', 385.5, '2026-10-14T09:00:00Z', '2026-10-14T09:06:25.5Z'),
    (34, 6, 1, 'xgb-p90-d7-lag4w', 'completed', 430.0, '2026-10-15T09:30:00Z', '2026-10-15T09:37:10Z'),
    (35, 6, 3, 'xgb-p90-d7-lag8w', 'completed', 452.0, '2026-10-16T10:00:00Z', '2026-10-16T10:07:32Z'),
    (36, 6, 3, 'xgb-p90-d8-live', 'running', NULL, '2026-11-28T16:30:00Z', NULL);

INSERT INTO run_params (run_id, param_key, param_value) VALUES
    (1, 'learning_rate', '0.05'), (1, 'max_depth', '6'), (1, 'lag_window_days', '0'),
    (2, 'learning_rate', '0.05'), (2, 'max_depth', '6'), (2, 'lag_window_days', '7'),
    (3, 'learning_rate', '0.03'), (3, 'max_depth', '8'), (3, 'lag_window_days', '30'),
    (4, 'learning_rate', '0.03'), (4, 'max_depth', '7'), (4, 'subsample', '0.8'),
    (5, 'learning_rate', '0.03'), (5, 'max_depth', '7'), (5, 'colsample_bytree', '0.7'),
    (6, 'learning_rate', '0.03'), (6, 'lag_window_days', '90'),
    (7, 'learning_rate', '0.02'), (7, 'cv_folds', '10'),

    (8, 'class_weight', '1.0'), (8, 'depth', '6'), (8, 'iterations', '1000'),
    (9, 'class_weight', '5.0'), (9, 'depth', '6'), (9, 'iterations', '1200'),
    (10, 'class_weight', '10.0'), (10, 'depth', '6'), (10, 'iterations', '1500'),
    (11, 'class_weight', '12.0'), (11, 'depth', '7'), (11, 'l2_leaf_reg', '5.0'),
    (12, 'class_weight', '8.0'), (12, 'depth', '7'), (12, 'l2_leaf_reg', '3.0'),
    (13, 'class_weight', '8.0'), (13, 'task_type', 'GPU'),

    (14, 'lora_rank', '4'), (14, 'learning_rate', '2e-4'), (14, 'epochs', '3'),
    (15, 'lora_rank', '8'), (15, 'learning_rate', '1e-4'), (15, 'epochs', '4'),
    (16, 'lora_rank', '16'), (16, 'learning_rate', '1e-4'), (16, 'epochs', '4'),
    (17, 'lora_rank', '16'), (17, 'learning_rate', '8e-5'), (17, 'epochs', '5'),
    (18, 'lora_rank', '32'), (18, 'batch_size', '64'),
    (19, 'lora_rank', '16'), (19, 'loss', 'focal'),

    (20, 'ngram_range', '1-2'), (20, 'analyzer', 'word'), (20, 'model', 'logreg'),
    (21, 'ngram_range', '3-5'), (21, 'analyzer', 'char_wb'), (21, 'model', 'logreg'),
    (22, 'ngram_range', '3-5'), (22, 'C', '1.0'), (22, 'model', 'linear_svc'),
    (23, 'ngram_range', '3-5'), (23, 'C', '0.5'), (23, 'model', 'linear_svc'),
    (24, 'ngram_range', '1-2+3-5'), (24, 'C', '0.7'), (24, 'model', 'linear_svc'),

    (25, 'hidden_size', '16'), (25, 'use_holidays', 'false'),
    (26, 'hidden_size', '16'), (26, 'use_holidays', 'true'),
    (27, 'hidden_size', '32'), (27, 'use_holidays', 'true'),
    (28, 'hidden_size', '32'), (28, 'dropout', '0.2'),
    (29, 'hidden_size', '64'), (29, 'learning_rate', '1e-2'),
    (30, 'hidden_size', '64'), (30, 'learning_rate', '3e-3'),

    (31, 'max_depth', '5'), (31, 'learning_rate', '0.05'), (31, 'alpha', '0.90'),
    (32, 'max_depth', '6'), (32, 'learning_rate', '0.05'), (32, 'alpha', '0.90'),
    (33, 'max_depth', '6'), (33, 'learning_rate', '0.03'), (33, 'alpha', '0.90'),
    (34, 'max_depth', '7'), (34, 'lag_weeks', '4'), (34, 'alpha', '0.90'),
    (35, 'max_depth', '7'), (35, 'lag_weeks', '8'), (35, 'alpha', '0.90'),
    (36, 'max_depth', '8'), (36, 'lag_weeks', '8');

INSERT INTO run_metrics (run_id, metric_key, metric_value, step, recorded_at) VALUES
    -- pr_auc has 2 same metrics in run 3 and 5 to test dense_rank 
    (1, 'pr_auc', 0.802, 1, '2026-10-01T08:02:00Z'),
    (1, 'pr_auc', 0.829, 2, '2026-10-01T08:04:30Z'),
    (1, 'pr_auc', 0.841, 3, '2026-10-01T08:06:50Z'),
    (1, 'val_loss', 0.148, 3, '2026-10-01T08:06:50Z'),

    (2, 'pr_auc', 0.818, 1, '2026-10-02T09:12:30Z'),
    (2, 'pr_auc', 0.846, 2, '2026-10-02T09:15:00Z'),
    (2, 'pr_auc', 0.858, 3, '2026-10-02T09:17:45Z'),
    (2, 'val_loss', 0.136, 3, '2026-10-02T09:17:45Z'),

    (3, 'pr_auc', 0.835, 1, '2026-10-03T10:03:00Z'),
    (3, 'pr_auc', 0.862, 2, '2026-10-03T10:06:30Z'),
    (3, 'pr_auc', 0.874, 3, '2026-10-03T10:10:10Z'),
    (3, 'val_loss', 0.125, 3, '2026-10-03T10:10:10Z'),

    (4, 'pr_auc', 0.844, 1, '2026-10-04T11:23:00Z'),
    (4, 'pr_auc', 0.871, 2, '2026-10-04T11:26:00Z'),
    (4, 'pr_auc', 0.889, 3, '2026-10-04T11:28:55Z'),
    (4, 'val_loss', 0.114, 3, '2026-10-04T11:28:55Z'),

    (5, 'pr_auc', 0.839, 1, '2026-10-05T14:03:00Z'),
    (5, 'pr_auc', 0.866, 2, '2026-10-05T14:06:00Z'),
    (5, 'pr_auc', 0.874, 3, '2026-10-05T14:08:45Z'),
    (5, 'val_loss', 0.122, 3, '2026-10-05T14:08:45Z'),

    (6, 'pr_auc', 0.710, 1, '2026-10-06T09:01:00Z'),
    (7, 'pr_auc', 0.851, 1, '2026-11-28T16:25:00Z'),

    -- Experiment 2
    (8, 'pr_auc', 0.812, 1, '2026-10-07T08:36:00Z'),
    (8, 'pr_auc', 0.834, 2, '2026-10-07T08:42:50Z'),
    (9, 'pr_auc', 0.829, 1, '2026-10-08T10:07:00Z'),
    (9, 'pr_auc', 0.853, 2, '2026-10-08T10:14:00Z'),
    (10, 'pr_auc', 0.840, 1, '2026-10-09T11:23:00Z'),
    (10, 'pr_auc', 0.861, 2, '2026-10-09T11:30:55Z'),
    (11, 'pr_auc', 0.836, 1, '2026-10-10T13:09:00Z'),
    (11, 'pr_auc', 0.857, 2, '2026-10-10T13:18:00Z'),
    (12, 'pr_auc', 0.848, 1, '2026-10-11T15:38:00Z'),
    (12, 'pr_auc', 0.872, 2, '2026-10-11T15:46:30Z'),

    -- Experiment 3
    (14, 'f1_macro', 0.742, 1, '2026-10-02T12:10:00Z'),
    (14, 'f1_macro', 0.785, 2, '2026-10-02T12:20:00Z'),
    (14, 'f1_macro', 0.804, 3, '2026-10-02T12:30:35Z'),
    (15, 'f1_macro', 0.761, 1, '2026-10-04T13:12:00Z'),
    (15, 'f1_macro', 0.809, 2, '2026-10-04T13:24:00Z'),
    (15, 'f1_macro', 0.826, 3, '2026-10-04T13:36:45Z'),
    (16, 'f1_macro', 0.774, 1, '2026-10-06T14:45:00Z'),
    (16, 'f1_macro', 0.821, 2, '2026-10-06T15:00:00Z'),
    (16, 'f1_macro', 0.838, 3, '2026-10-06T15:14:45Z'),
    (17, 'f1_macro', 0.782, 1, '2026-10-08T16:17:00Z'),
    (17, 'f1_macro', 0.834, 2, '2026-10-08T16:35:00Z'),
    (17, 'f1_macro', 0.851, 3, '2026-10-08T16:51:55Z'),
    (19, 'f1_macro', 0.790, 1, '2026-11-28T16:05:00Z'),

    -- Experiment 4
    (20, 'f1_macro', 0.752, 1, '2026-10-10T09:00:38Z'),
    (21, 'f1_macro', 0.779, 1, '2026-10-11T09:30:53Z'),
    (22, 'f1_macro', 0.794, 1, '2026-10-12T10:16:00Z'),
    (23, 'f1_macro', 0.808, 1, '2026-10-13T11:00:58Z'),
    (24, 'f1_macro', 0.801, 1, '2026-10-14T11:46:13Z'),

    -- Experiment 5 (symmetric mean absolute percentage error, lower is better)
    (25, 'smape', 18.4, 1, '2026-10-03T07:12:00Z'),
    (25, 'smape', 16.9, 2, '2026-10-03T07:23:35Z'),
    (26, 'smape', 17.1, 1, '2026-10-05T07:42:00Z'),
    (26, 'smape', 15.2, 2, '2026-10-05T07:55:05Z'),
    (27, 'smape', 16.0, 1, '2026-10-07T08:16:00Z'),
    (27, 'smape', 14.3, 2, '2026-10-07T08:32:55Z'),
    (28, 'smape', 15.4, 1, '2026-10-09T09:02:00Z'),
    (28, 'smape', 13.8, 2, '2026-10-09T09:19:00Z'),
    (30, 'smape', 16.5, 1, '2026-10-11T10:08:00Z'),

    -- Experiment 6 (symmetric mean absolute percentage error, lower is better)
    (31, 'smape', 16.8, 1, '2026-10-12T08:04:50Z'),
    (32, 'smape', 15.9, 1, '2026-10-13T08:35:35Z'),
    (33, 'smape', 15.1, 1, '2026-10-14T09:06:20Z'),
    (34, 'smape', 14.0, 1, '2026-10-15T09:37:05Z'),
    (35, 'smape', 14.4, 1, '2026-10-16T10:07:30Z');

INSERT INTO registered_models (id, project_id, name, description, created_at) VALUES
    (1, 1, 'fraud-scorer-eu', 'Primary LightGBM scorer for EU card traffic', '2026-10-01T09:00:00Z'),
    (2, 1, 'fraud-shadow-cb', 'Shadow CatBoost candidate for secondary verification', '2026-10-11T16:00:00Z'),
    (3, 2, 'ticket-router-xlmr', 'Multilingual XLM-R LoRA router for 14 support queues', '2026-10-02T13:00:00Z'),
    (4, 2, 'ticket-router-linear', 'Low-latency linear fallback classifier', '2026-10-13T11:30:00Z'),
    (5, 3, 'hub-demand-p90', 'Weekly P90 safety-stock demand forecaster', '2026-10-15T10:00:00Z');

INSERT INTO model_versions (id, registered_model_id, run_id, version, stage, artifact_uri, created_at, updated_at) VALUES
    (1, 1, 1, 1, 'archived', 's3://ml-artifacts/card-fraud/lgbm-v1/model.txt', '2026-10-01T09:05:00Z', '2026-10-04T12:15:00Z'),
    (2, 1, 4, 2, 'production', 's3://ml-artifacts/card-fraud/lgbm-v2/model.txt', '2026-10-04T12:00:00Z', '2026-10-04T12:15:00Z'),
    (3, 1, 5, 3, 'staging', 's3://ml-artifacts/card-fraud/lgbm-v3/model.txt', '2026-10-05T15:00:00Z', '2026-10-05T15:20:00Z'),
    (4, 2, 12, 1, 'none', 's3://ml-artifacts/card-fraud/cb-v1/model.cbm', '2026-10-11T16:05:00Z', '2026-10-11T16:05:00Z'),
    (5, 3, 14, 1, 'archived', 's3://ml-artifacts/ticket-routing/xlmr-v1/adapter.safetensors', '2026-10-02T13:10:00Z', '2026-10-08T17:30:00Z'),
    (6, 3, 17, 2, 'production', 's3://ml-artifacts/ticket-routing/xlmr-v2/adapter.safetensors', '2026-10-08T17:10:00Z', '2026-10-08T17:30:00Z'),
    (7, 4, 23, 1, 'staging', 's3://ml-artifacts/ticket-routing/linear-v1/model.joblib', '2026-10-13T11:35:00Z', '2026-10-13T12:00:00Z'),
    (8, 5, 34, 1, 'production', 's3://ml-artifacts/demand-forecast/xgb-p90-v1/model.ubj', '2026-10-15T10:10:00Z', '2026-10-15T11:00:00Z'),
    (9, 5, 35, 2, 'none', 's3://ml-artifacts/demand-forecast/xgb-p90-v2/model.ubj', '2026-10-16T10:30:00Z', '2026-10-16T10:30:00Z');

SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT COALESCE(MAX(id), 1) FROM users));
SELECT setval(pg_get_serial_sequence('projects', 'id'), (SELECT COALESCE(MAX(id), 1) FROM projects));
SELECT setval(pg_get_serial_sequence('experiments', 'id'), (SELECT COALESCE(MAX(id), 1) FROM experiments));
SELECT setval(pg_get_serial_sequence('runs', 'id'), (SELECT COALESCE(MAX(id), 1) FROM runs));
SELECT setval(pg_get_serial_sequence('run_params', 'id'), (SELECT COALESCE(MAX(id), 1) FROM run_params));
SELECT setval(pg_get_serial_sequence('run_metrics', 'id'), (SELECT COALESCE(MAX(id), 1) FROM run_metrics));
SELECT setval(pg_get_serial_sequence('registered_models', 'id'), (SELECT COALESCE(MAX(id), 1) FROM registered_models));
SELECT setval(pg_get_serial_sequence('model_versions', 'id'), (SELECT COALESCE(MAX(id), 1) FROM model_versions));

COMMIT;
