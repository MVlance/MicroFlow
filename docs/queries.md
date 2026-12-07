# Прості та аналітичні SQL-запити MicroFlow

Усі запити знаходяться в шарі репозиторіїв (`src/repositories/`). Прості вибірки реалізовані через SQLAlchemy 2.0 Core/ORM (`select`, `join`, `outerjoin`, `ilike`), а складні аналітичні запити - через статичний параметризований `sqlalchemy.text()` у `src/repositories/analytics_repository.py`.

Захист від SQL-ін'єкцій:
- Усі фільтри, пошукові шаблони та пороги передаються виключно як bind-параметри (`:project_id`, `:metric_key`, `:min_runs` тощо).
- Динамічне сортування `ORDER BY` проходить через фіксований allowlist-словник `_SORT_COLUMNS` у кожному репозиторії та перевірку `sort_order in {"asc", "desc"}`.
- У лідерборді напрямок оптимізації (`higher_is_better=True` або `False`) обирає одну з двох повністю статичних SQL-констант (`_LEADERBOARD_DESC_SQL` або `_LEADERBOARD_ASC_SQL`) без будь-якої конкатенації рядків.

---

## Прості SELECT-запити

### 1. Активні експерименти проєкту

- **Реалізація:** `ExperimentRepository.list_active_by_project` (`src/repositories/experiment_repository.py`)
- **API:** `GET /api/v1/projects/{project_id}/experiments`
- **Таблиці:** `experiments` `JOIN` `projects` `JOIN` `users` (власник проєкту для `owner_id` та `owner_username`).
- **Фільтри:** `e.project_id = :project_id`, автоматичне відсікання soft-deleted рядків (`e.deleted_at IS NULL`, `p.deleted_at IS NULL`, `u.deleted_at IS NULL`), опціональний регістронезалежний пошук `ILIKE` по `e.name` та `e.hypothesis`, опціональний `e.created_at >= :created_after`.
- **Сортування та пагінація:** allowlist `_SORT_COLUMNS = {"created_at", "name", "id"}` із детермінованим tie-break по `experiments.id`, `LIMIT`/`OFFSET` та окремий `COUNT(experiments.id)` для `total`.

### 2. Список ранів експерименту

- **Реалізація:** `RunRepository.list_by_experiment` (`src/repositories/run_repository.py`)
- **API:** `GET /api/v1/experiments/{experiment_id}/runs`
- **Таблиці:** `runs` `JOIN` `experiments` `JOIN` `projects` `JOIN` `users` (автор рану для `author_username`).
- **Фільтри:** `r.experiment_id = :experiment_id`, `e.deleted_at IS NULL`, `p.deleted_at IS NULL`, `u.deleted_at IS NULL`, опціональні `r.status = :status`, `r.duration_sec >= :min_duration_sec`, `r.duration_sec <= :max_duration_sec`.
- **Сортування та пагінація:** allowlist `_SORT_COLUMNS = {"started_at", "duration_sec", "name", "id"}`, `LIMIT`/`OFFSET` і `total`. Ефективно використовує складений індекс `idx_runs_experiment_status`.

### 3. Реєстр моделей проєкту з поточною production-версією

- **Реалізація:** `ModelRegistryRepository.list_by_project_with_production` (`src/repositories/model_registry_repository.py`)
- **API:** `GET /api/v1/projects/{project_id}/models`
- **Таблиці:** `registered_models` `JOIN` `projects` (`p.deleted_at IS NULL`) `LEFT JOIN` `model_versions` (умова `mv.registered_model_id = rm.id AND mv.stage = 'production'`) `LEFT JOIN` `runs` (`r.id = mv.run_id`).
- **Особливість:** частковий унікальний індекс `uq_single_prod_version` гарантує, що для кожної моделі приєднається щонайбільше один `production`-рядок, тому `LEFT JOIN` ніколи не дублює моделі. Якщо модель ще не викатана в production (наприклад, `fraud-shadow-cb` або `ticket-router-linear` у `seed.sql`), вона все одно потрапляє у видачу зі значеннями `NULL` у полях `production_*`.
- **Пошук, сортування та пагінація:** опціональний `ILIKE` по `name`/`description`, allowlist `_SORT_COLUMNS = {"created_at", "name", "id"}`, `LIMIT`/`OFFSET` і `total`.

---

## Складні аналітичні запити

Усі результати нижче отримані реальним виконанням запитів із `src/repositories/analytics_repository.py` на демо-даних із `scripts/seed.sql` у PostgreSQL 16.

### Запит 1. Лідерборд: Топ-N ранів у кожному експерименті за метрикою

**Бізнес-питання:** які найкращі завершені запуски в кожному активному експерименті проєкту за цільовою метрикою (наприклад, `pr_auc` або `smape`), і хто їхній автор?

**Реалізація:** `AnalyticsRepository.get_experiment_leaderboard` (`GET /api/v1/analytics/projects/{project_id}/leaderboard`).

**SQL-запит (`higher_is_better=True`, константа `_LEADERBOARD_DESC_SQL`):**
```sql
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
ORDER BY experiment_id ASC, rank_in_experiment ASC, run_id ASC;
```
*(Для метрик помилки, де менше значення краще, використовується статична константа `_LEADERBOARD_ASC_SQL` із `MIN(rm.metric_value)` та `ORDER BY best_metric_value ASC`.)*

**Пояснення:**
- Об'єднуються 5 таблиць (`projects`, `experiments`, `runs`, `run_metrics`, `users`), відкидаються soft-deleted сутності та незавершені рани (`failed`, `running`, `killed`).
- Перша CTE `run_best_metrics` агрегує найкраще значення метрики по всіх кроках для кожного рану.
- Друга CTE `ranked_runs` ранжує рани окремо в межах кожного експерименту через `DENSE_RANK() OVER (PARTITION BY experiment_id ...)`.
- Чому `DENSE_RANK()`, а не `ROW_NUMBER()` чи `RANK()`: при однаковому результаті двох ранів `ROW_NUMBER()` довільно обрізав би один із них або присвоїв різні ранги, а `RANK()` пропустив би наступне місце (`1, 2, 2, 4`), через що 3-й найкращий результат випав би з Топ-3. `DENSE_RANK()` дає послідовну нумерацію `1, 2, 2, 3`.

**Реальний результат на `scripts/seed.sql` (`project_id = 1`, `metric_key = 'pr_auc'`, `higher_is_better = True`, `top_n = 3`):**

| experiment_id | experiment_name | run_id | run_name | author_username | metric_key | best_metric_value | rank_in_experiment |
|---:|---|---:|---|---|---|---:|---:|
| 1 | `lgbm-velocity-lags` | 4 | `lgbm-lag30d-d7-sub08` | `dmytro.k` | `pr_auc` | 0.889 | 1 |
| 1 | `lgbm-velocity-lags` | 3 | `lgbm-lag30d-d8-lr003` | `olena.s` | `pr_auc` | 0.874 | 2 |
| 1 | `lgbm-velocity-lags` | 5 | `lgbm-lag30d-d7-col07` | `olena.s` | `pr_auc` | 0.874 | 2 |
| 1 | `lgbm-velocity-lags` | 2 | `lgbm-lag7d-d6-lr005` | `dmytro.k` | `pr_auc` | 0.858 | 3 |
| 2 | `catboost-class-weights` | 12 | `cb-w8-d7-l2reg3` | `dmytro.k` | `pr_auc` | 0.872 | 1 |
| 2 | `catboost-class-weights` | 10 | `cb-w10-d6-iter1500` | `olena.s` | `pr_auc` | 0.861 | 2 |
| 2 | `catboost-class-weights` | 11 | `cb-w12-d7-l2reg5` | `olena.s` | `pr_auc` | 0.857 | 3 |

У експерименті `lgbm-velocity-lags` рани `3` і `5` мають нічию (`0.874`), обидва отримують `rank_in_experiment = 2`, а ран `2` (`0.858`) залишається у Топ-3 із рангом `3`.

**Реальний результат для режиму `higher_is_better = False` (`project_id = 3`, `metric_key = 'smape'`, `top_n = 3`):**

| experiment_id | experiment_name | run_id | run_name | author_username | metric_key | best_metric_value | rank_in_experiment |
|---:|---|---:|---|---|---|---:|---:|
| 5 | `tft-holiday-calendar` | 28 | `tft-h32-hol-v2-drop02` | `taras.m` | `smape` | 13.8 | 1 |
| 5 | `tft-holiday-calendar` | 27 | `tft-h32-hol-v1` | `dmytro.k` | `smape` | 14.3 | 2 |
| 5 | `tft-holiday-calendar` | 26 | `tft-h16-hol-v1` | `taras.m` | `smape` | 15.2 | 3 |
| 6 | `xgb-quantile-p90` | 34 | `xgb-p90-d7-lag4w` | `dmytro.k` | `smape` | 14.0 | 1 |
| 6 | `xgb-quantile-p90` | 35 | `xgb-p90-d7-lag8w` | `taras.m` | `smape` | 14.4 | 2 |
| 6 | `xgb-quantile-p90` | 33 | `xgb-p90-d6-lr003` | `taras.m` | `smape` | 15.1 | 3 |

---

### Запит 2. Трекер прогресу метрики (Delta Tracking)

**Бізнес-питання:** як змінюється фінальна метрика експерименту від запуску до запуску, який приріст дав кожен новий ран відносно попереднього та який згладжений тренд по 3 останніх ранах?

**Реалізація:** `AnalyticsRepository.get_metric_progress` (`GET /api/v1/analytics/experiments/{experiment_id}/progress`).

**SQL-запит (`_METRIC_PROGRESS_SQL`):**
```sql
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
ORDER BY started_at ASC, run_id ASC;
```

**Пояснення:**
- У CTE `run_final_metrics` ідіоматичний PostgreSQL-оператор `DISTINCT ON (r.id) ... ORDER BY r.id, rm.step DESC` бере саме фінальний (останній) крок кожного завершеного рану, а не максимум на проміжній епосі.
- Зовнішній запит впорядковує рани хронологічно (`ORDER BY started_at ASC, run_id ASC`) і трьома віконними функціями рахує попереднє значення (`LAG`), дельту відносно попереднього рану та ковзне середнє на вікні до 3 ранів (`ROWS BETWEEN 2 PRECEDING AND CURRENT ROW`).

**Реальний результат на `scripts/seed.sql` (`experiment_id = 1`, `metric_key = 'pr_auc'`):**

| run_id | run_name | started_at | final_step | metric_value | previous_value | delta_from_prev | rolling_avg_3 |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | `lgbm-base-d6-lr005` | `2026-10-01 08:00:00+00` | 3 | 0.841 | `NULL` | `NULL` | 0.8410 |
| 2 | `lgbm-lag7d-d6-lr005` | `2026-10-02 09:10:00+00` | 3 | 0.858 | 0.841 | +0.017 | 0.8495 |
| 3 | `lgbm-lag30d-d8-lr003` | `2026-10-03 10:00:00+00` | 3 | 0.874 | 0.858 | +0.016 | 0.8577 |
| 4 | `lgbm-lag30d-d7-sub08` | `2026-10-04 11:20:00+00` | 3 | 0.889 | 0.874 | +0.015 | 0.8737 |
| 5 | `lgbm-lag30d-d7-col07` | `2026-10-05 14:00:00+00` | 3 | 0.874 | 0.889 | -0.015 | 0.8790 |

*(Незавершені рани `6` зі статусом `failed` та `7` зі статусом `running` автоматично виключені. Значення `rolling_avg_3` і `delta_from_prev` у таблиці округлені до 4 знаків для читабельності; PostgreSQL повертає повну точність `DOUBLE PRECISION`.)*

---

### Запит 3. Зведення продуктивності проєктів

**Бізнес-питання:** які активні проєкти мають щонайменше 3 запуски, яка в них частка успішних ранів (Success Rate), скільки обчислювального часу вони спожили та скільки моделей доведено до `production`?

**Реалізація:** `AnalyticsRepository.get_projects_performance_summary` (`GET /api/v1/analytics/projects/performance`).

**SQL-запит (`_PROJECTS_PERFORMANCE_SQL`):**
```sql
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
ORDER BY success_rate_pct DESC, total_runs DESC, p.id ASC;
```

**Пояснення:**
- **Захист від join fan-out:** якби `model_versions` приєднувалася напряму до `runs` в основному `GROUP BY`, то ран із кількома зареєстрованими версіями дублювався б, викривляючи `COUNT(r.id)` і `SUM(r.duration_sec)`. Попередня агрегація в CTE `project_deployments` гарантує щонайбільше один рядок на `project_id`, тому метрики ранів залишаються точними (це окремо перевіряється інтеграційним тестом `test_projects_performance_summary_having_and_no_deployment_fanout`).
- **Умовна агрегація:** `COUNT(*) FILTER (WHERE ...)` дає чистий і швидкий підрахунок `completed_runs`, `failed_runs`, `prod_models_count` і `success_rate_pct` без зайвих підзапитів або `CASE WHEN`.
- **Фільтрація груп:** `HAVING COUNT(r.id) >= :min_runs` (за замовчуванням `3`) відсікає проєкти без достатньої історії запусків.
- **Обробка `NULL` у `duration_sec`:** запуски зі статусом `running` мають `duration_sec = NULL`; вони враховуються в `total_runs`, але `AVG(r.duration_sec)` коректно ігнорує `NULL` (наприклад, для `card-fraud-scoring`: `7362.6 / 12 завершених і failed ранів = 613.55`).

**Реальний результат на `scripts/seed.sql` (`min_runs = 3`):**

| project_id | project_name | owner_username | total_runs | completed_runs | failed_runs | success_rate_pct | total_duration_sec | avg_duration_sec | prod_models_count | total_model_versions |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | `support-ticket-routing` | `olena.s` | 11 | 9 | 1 | 81.82 | 10332.0 | 1033.20 | 1 | 3 |
| 1 | `card-fraud-scoring` | `dmytro.k` | 13 | 10 | 2 | 76.92 | 7362.6 | 613.55 | 1 | 4 |
| 3 | `hub-demand-forecast` | `taras.m` | 12 | 9 | 1 | 75.00 | 9787.5 | 889.77 | 1 | 2 |
