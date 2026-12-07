# Архітектура MicroFlow

## Багатошарова структура додатку

Код розділено на шари з одностороннім напрямком залежностей:

```text
HTTP / Swagger UI
       |
       v
    src/api/              FastAPI роутери, DI (get_db) та exception handlers
       |
       v
  src/schemas/            Pydantic DTO для валідацій
       |
       v
 src/services/            Бізнес-правила, валідатори на python, commit та rollback
       |
       v
src/repositories/         SQLAlchemy та SQL-запити (тільки flush)
       |
       v
   src/models/            ORM-моделі (синхронізовані з migrations/)
       |
       v
   PostgreSQL             Обмеження 3НФ, FK CASCADE/RESTRICT, CHECK, часткові індекси
```

# Прості та аналітичні SQL-запити

Усі запити знаходяться в шарі репозиторіїв (`src/repositories/`). Прості вибірки реалізовані через SQLAlchemy (`select`, `join`, `outerjoin`, `ilike`), а OLAP - через `sqlalchemy.text()` у `src/repositories/analytics_repository.py`.

Захист від SQL-ін'єкцій:
- Усі фільтри, пошукові шаблони та пороги передаються виключно як bind-параметри (наприклад, `:project_id`, `:metric_key`, `:min_runs`).
- Динамічне сортування `ORDER BY` проходить через прописаний на початку класу словник (по типу allowlist) `_SORT_COLUMNS` у кожному репозиторії та перевірку `sort_order in {"asc", "desc"}`.
- У лідерборді напрямок оптимізації (`higher_is_better=True` або `False`) обирає одну з двох констант (`_LEADERBOARD_DESC_SQL` або `_LEADERBOARD_ASC_SQL`), взагалі без конкатенації рядків.

---

### Ключові принципи розподілу відповідальності

1. **Межі транзакцій належать сервісам, а не репозиторіям:**
   Репозиторії виконують лише `flush()`, щоб отримати згенеровані ID або перевірити обмеження БД в поточній транзакції. Сервіси викликають `session.commit()` після завершення всієї операції та `session.rollback()` у блоці `except`. Таким чином `RunService.log_completed_run` об'єднує 4-5 записів у різних таблицях в одну атомарну транзакцію.
2. **Розділення `src/models/` і `src/schemas/`:**
   - `src/models/` описує фізичне зберігання в PostgreSQL (колонки, зв'язки, індекси).
   - `src/schemas/` описує API (Pydantic, `NonBlankStr`, `FiniteFloat`, `PaginatedResponse[T]`, `ConfigDict(from_attributes=True)`). Це приховує внутрішні поля по типу `deleted_at` і дозволяє зручно повертати структури з `JOIN` (`ExperimentListItem`, `ProjectModelSummary`, `RunDetailRead`).
3. **Легкі роутери та єдина точка ін'єкції БД (`get_db`):**
   Роутери в `src/api/routers/` не містять SQL і `try/except`. Усі 6 сервісів у `src/api/dependencies.py` та `/health` отримують сесію через `get_db`. В інтеграційних тестах достатньо підмінити `app.dependency_overrides[get_db]`, щоб переключити весь API на `microflow_test`.
4. **Без зайвих абстракцій:**
   Репозиторії написані прямо під конкретні сценарії (без `GenericCRUDRepository`), тому кожен SQL-запит відносно легко читається і перевіряється (легше, ніж могло би бути).

---

## Основні транзакційні сценарії

### 1. Комплексне створення: `RunService.log_completed_run`

Реалізовано у `src/services/run_service.py`. В одній транзакції виконує:
1. Валідацію через `src/services/validators.py`: порядок дат (`ended_at >= started_at`), обчислення або перевірка `duration_sec >= 0`, перевірка унікальності `param_key` та `(metric_key, step)`, відсіювання `NaN` та `Inf`.
2. Перевірку існування й активності експерименту, проєкту, до якого він належить та автора (`get_by_id(..., include_deleted=True)` -> `404 EntityNotFoundError` або `422 InactiveEntityError`).
3. Вставку запису `runs` (`status='completed'`) з `flush()`.
4. Вставку `run_params` (`bulk_insert_params`) та `run_metrics` (`bulk_insert_metrics`) через `sqlalchemy.insert()` з уніфікованим ключем `recorded_at` для всього батчу.
5. Якщо передано `register_model`:
   - `ModelRegistryRepository.get_or_create_for_update()` виконує `INSERT INTO registered_models ... ON CONFLICT (project_id, name) DO NOTHING`, після чого `SELECT ... FOR UPDATE`. Така зв'язка реалізує обчислення версій навіть при паралельному створенні найпершої версії нової моделі.
   - `get_next_version_number()` рахує `COALESCE(MAX(version), 0) + 1` під блокуванням і створює `ModelVersion(stage='none')`.
6. `session.commit()` і повернення повної сутності `RunDetailRead` (з `author_username` і відсортованими списками параметрів, метрик та версій).
7. При будь-якій помилці на будь-якому кроці (включно з помилками після вставки `runs` або `registered_models`) виконується `session.rollback()`, і стан БД повертається до того, яким він і був після останнього `commit()`.

### 2. Захист від race conditions: `ModelRegistryService.promote_model_version`

Реалізовано у `src/services/model_registry_service.py`.

Життєвий цикл стадій зафіксований у `ALLOWED_STAGE_TRANSITIONS` (`src/services/validators.py`):
- `none` -> `staging`, `archived`
- `staging` -> `production`, `archived`
- `production` -> `archived`
- `archived` -> термінальний стан (з якого переходи заборонені)

Алгоритм в одній транзакції:
1. Читає цільову `ModelVersion` для визначення `registered_model_id` (інакше `ModelVersionNotFoundError`).
2. Блокує батьківський рядок у `registered_models` через `lock_model_for_update()` (`SELECT ... FOR UPDATE`). Це вибудовує всі одночасні зміни стадій однієї моделі в чергу.
3. Повторно перечитує `ModelVersion` разом із `Run` (`with_run=True, refresh=True`, що додає `execution_options(populate_existing=True)`). Якщо інша транзакція змінила стадію, поки поточна чекала на блокування, валідація виконується на актуальному стані з БД, а не на кеші identity map.
4. Перевіряє валідність переходу (`validate_stage_transition`) і для `staging`/`production` вимагає `version.run.status == 'completed'` (інакше `RunNotEligibleForPromotionError`).
5. Якщо `target_stage == 'production'`:
   - Викликає `archive_current_production()` (`UPDATE ... SET stage = 'archived', updated_at = NOW() ... RETURNING id`) і робить `flush()` до запису нової production-версії. Без проміжного `flush()` postgres відхилив би оновлення через частковий унікальний індекс `uq_single_prod_version`.
6. Оновлює цільову версію (`update_version_stage`), робить `commit()` і повертає `PromoteStageResponse` з `archived_previous_version_id`.

### 3. Soft Delete та Hard Delete

- **Soft delete (`projects`, `experiments`, `users`):**
  - `ProjectRepository.soft_delete` в одній транзакції проставляє `deleted_at = NOW()` проєкту і каскадно всім його активним експериментам.
  - `ExperimentRepository.soft_delete` проставляє `deleted_at = NOW()` конкретному експерименту.
  - Усі звичайні вибірки в коді автоматично фільтрують `deleted_at IS NULL`.
  - Часткові унікальні індекси `uq_projects_active_name` та `uq_experiments_active_project_name` дозволяють повторно створювати активні проєкти й експерименти з тими самими назвами після видалення.
- **Hard delete (`runs`):**
  - `RunRepository.hard_delete` виконує `DELETE FROM runs WHERE id = :run_id`.
  - PostgreSQL автоматично очищає `run_params` і `run_metrics` за `ON DELETE CASCADE`.
  - Якщо на ран посилається хоча б один запис `model_versions`, PostgreSQL блокує видалення через `ON DELETE RESTRICT` (SQLSTATE 23503). `RunService.hard_delete_run` робить `rollback()` і кидає `RunLinkedToModelError` (409 error), зберігаючи ран, параметри, метрики й версію моделі в БД.

---

## Обробка помилок

Усі винятки БД транслюються через `pg_error_info()` (`src/services/_errors.py`), яка читає `sqlstate` та `diag.constraint_name` з `IntegrityError`:

| SQLSTATE | Умова / контекст | Виняток із `src/exceptions.py` | HTTP |
|---|---|---|---|
| `23505` | Порушення `uq_single_prod_version` у `promote_model_version` | `ConcurrentModificationError` | 409 |
| `23505` | Інші `UNIQUE` обмеження (`username`, `email`, активні назви) | `DuplicateEntityError` | 409 |
| `23503` | `DELETE FROM runs` при наявності `model_versions` (`RESTRICT`) | `RunLinkedToModelError` | 409 |
| `23503` | Відсутній батьківський запис при створенні | `UserNotFoundError` / `ProjectNotFoundError` / `EntityNotFoundError` | 404 |
| `23514` | Порушення `CHECK`-обмеження в БД | `DomainValidationError` | 422 |

Ієрархія `MicroFlowError` (`src/exceptions.py`) об'єднує 3 групи:
- **404 (`EntityNotFoundError`):** `UserNotFoundError`, `ProjectNotFoundError`, `ExperimentNotFoundError`, `RunNotFoundError`, `RegisteredModelNotFoundError`, `ModelVersionNotFoundError`.
- **422 (`DomainValidationError`):** `InactiveEntityError`, `InvalidMetricValueError`, `InvalidParamError`, `InvalidTimestampError`.
- **409 (`ConflictError`):** `DuplicateEntityError`, `InvalidStageTransitionError`, `RunNotEligibleForPromotionError`, `RunLinkedToModelError`, `ConcurrentModificationError`.

У `src/api/main.py` зареєстровано два глобальні обробники:
- `handle_domain_error` мапить будь-який `MicroFlowError` на `exc.http_status` і тіло `ErrorResponse`.
- `handle_request_validation_error` перетворює `RequestValidationError` на HTTP `422` у тому ж форматі `ErrorResponse` (`code: "request_validation_error"`), очищуючи поля помилок до `loc`, `msg`, `type`.

---

## Стратегія тестування та результати покриття

Тести розділені на два рівні:

1. **Юніт-тести (`tests/unit/`, 64 тести):**
   Працюють без підключення до PostgreSQL. Перевіряють усі правила в `src/services/validators.py` (`NaN`/`Inf`, межі дат, часові пояси, дублікати ключів), повну матрицю 4x4 переходів стадій у `test_stage_transitions.py` та різні варіанти схем Pydantic у `test_schemas.py`.
2. **Інтеграційні тести (`tests/integration/`, 26 тестів):**
   Працюють на окремій тестовій БД `microflow_test` (`TEST_DATABASE_URL`):
   - Захист основної БД: `_assert_test_database()` у `tests/conftest.py` перевіряє, що ім'я БД закінчується на `_test`, і відмовляється запускати тести на інших базах.
   - Міграції та ізоляція: session-scope fixture `test_engine` один раз викликає `apply_migrations()`, а function-scope `clean_db` очищає всі 8 таблиць через `TRUNCATE ... RESTART IDENTITY CASCADE` перед кожним тестом.
   - Перевірка `ROLLBACK`: у `test_log_completed_run.py` через `monkeypatch` симулюється збій на `bulk_insert_metrics` і на `create_version`, після чого окрема сесія із `session_factory()` перевіряє, що в усіх 5 таблицях 0 рядків.
   - Перевірка конкурентності: у `test_promote_model_version.py` та `test_log_completed_run.py` використовуються `ThreadPoolExecutor(max_workers=2)` і `threading.Barrier(2)` з двома незалежними сесіями БД, щоб гарантувати реальне зіткнення на `SELECT ... FOR UPDATE`.
   - Перевірка API: `test_api.py` використовує `TestClient(app)` із підміною `get_db` і перевіряє всі 18 ендпоінтів та формат `ErrorResponse`.

### Реальні результати прогону (`pytest -v --cov=src --cov-report=term-missing`)

- Усього тестів: 90 passed (64 юніт + 26 інтеграційних) за 3.15s.
- Загальне покриття `src/`: 95% (1209 інструкцій, 62 пропущено):

| Шар / пакет                                      | Інструкцій | Пропущено | Покриття |
|--------------------------------------------------|-----------:|----------:|---------:|
| `src/models/`                                    |        133 |         0 |     100% |
| `src/schemas/`                                   |        235 |         0 |     100% |
| `src/exceptions.py`                              |         48 |         0 |     100% |
| `src/api/routers/`                               |         96 |         0 |     100% |
| `src/api/` (`main.py`, `dependencies.py`)        |         54 |         3 |      94% |
| `src/repositories/`                              |        239 |        10 |      96% |
| `src/services/` (включно з `validators.py` 100%) |        371 |        44 |      88% |
| `src/config.py`, `src/database.py`               |         33 |         5 |      85% |
| Разом по `src/`                              |   1209 |    62 |  95% |