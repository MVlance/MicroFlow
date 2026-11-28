# Технічна специфікація проєкту MicroFlow

## 1. Огляд проєкту

**MicroFlow** - backend-система для трекінгу ML-експериментів та ведення реєстру моделей (Experiment Tracking & Model Registry). Проєкт виконується як індивідуальна курсова робота з баз даних відповідно до методичних рекомендацій (`course_work.md`).

Технологічний стек:
- Python 3.12
- PostgreSQL 16
- SQLAlchemy 2.0 (declarative ORM + SQLAlchemy Core / параметризований `text()`)
- Pydantic v2 (DTO, валідація вхідних і вихідних даних)
- FastAPI (тонкий REST-шар з автогенерацією OpenAPI / Swagger UI)
- pytest (юніт- та інтеграційні тести на окремій тестовій БД)
- Docker + Docker Compose
- Чисті SQL-міграції у `migrations/`

Мовна політика:
- Увесь код, ідентифікатори, SQL, міграції та коментарі в коді: англійською мовою.
- Документація (`SPEC.md`, `README.md`, `docs/*.md`): українською мовою.

---

## 2. Фінальна структура каталогів

```text
microflow/
├── SPEC.md                                 # Ця технічна специфікація
├── README.md                               # Основна документація проєкту та інструкції запуску
├── pyproject.toml                          # Залежності, налаштування pytest та лінтера
├── Dockerfile                              # Образ FastAPI-додатку (Python 3.12-slim)
├── docker-compose.yml                      # Сервіси postgres (dev + test DB), migrate, app
├── .env.example                            # Шаблон змінних середовища
├── .gitignore                              # Ігнорування .env, __pycache__, .pytest_cache тощо
│
├── docs/
│   ├── schema.md                           # ERD (Mermaid), опис 8 таблиць, 3НФ, індекси
│   ├── queries.md                          # Опис 3 простих та 3 аналітичних SQL-запитів із прикладами
│   └── architecture.md                     # Шарова архітектура, транзакції, блокування
│
├── migrations/
│   ├── 001_initial_schema.sql              # Створення 8 таблиць, PK, FK, UNIQUE, CHECK
│   └── 002_indexes.sql                     # Індекси продуктивності та часткові індекси
│
├── scripts/
│   ├── migrate.py                          # Ідемпотентний раннер SQL-міграцій (з таблицею schema_migrations)
│   └── seed.sql                            # Демо-дані для перевірки Swagger UI та аналітики
│
├── src/
│   ├── __init__.py
│   ├── config.py                           # Налаштування підключення до БД зі змінних середовища
│   ├── database.py                         # SQLAlchemy 2.0 Engine, SessionLocal, Base
│   ├── exceptions.py                       # Ієрархія доменних винятків
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py                         # DeclarativeBase та спільні типи
│   │   ├── user.py                         # User
│   │   ├── project.py                      # Project
│   │   ├── experiment.py                   # Experiment
│   │   ├── run.py                          # Run, RunParam, RunMetric
│   │   └── model_registry.py               # RegisteredModel, ModelVersion
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── common.py                       # PaginatedResponse, ErrorResponse, SortOrder
│   │   ├── user.py                         # UserCreate, UserRead
│   │   ├── project.py                      # ProjectCreate, ProjectRead
│   │   ├── experiment.py                   # ExperimentCreate, ExperimentRead, ExperimentListItem
│   │   ├── run.py                          # LogCompletedRunRequest, RunParamIn, RunMetricIn, RunDetailRead, RunListItem
│   │   ├── model_registry.py               # RegisterModelInput, PromoteStageRequest, ModelVersionRead, ProjectModelSummary
│   │   └── analytics.py                    # LeaderboardEntry, MetricProgressPoint, ProjectPerformanceItem
│   │
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── user_repository.py              # CRUD та перевірка активності користувача
│   │   ├── project_repository.py           # Проєкти, soft delete, перевірка активності
│   │   ├── experiment_repository.py        # Експерименти, soft delete, простий SELECT #1
│   │   ├── run_repository.py               # Рани, batch insert params/metrics, hard delete, простий SELECT #2
│   │   ├── model_registry_repository.py    # Реєстр моделей, FOR UPDATE блокування, простий SELECT #3
│   │   └── analytics_repository.py         # 3 складні аналітичні SQL-запити (параметризований SQL)
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── validators.py                   # Чисті функції валідації (NaN/Inf, дати, переходи стадій)
│   │   ├── user_service.py                 # Створення та список користувачів
│   │   ├── project_service.py              # Створення, список, soft delete проєктів
│   │   ├── experiment_service.py           # Створення, список (SELECT #1), soft delete експериментів
│   │   ├── run_service.py                  # log_completed_run, список ранів (SELECT #2), hard_delete_run
│   │   ├── model_registry_service.py       # promote_model_version, реєстр моделей (SELECT #3)
│   │   └── analytics_service.py            # Фасад для 3 аналітичних запитів з перевіркою існування сутностей
│   │
│   └── api/
│       ├── __init__.py
│       ├── main.py                         # FastAPI app, обробники доменних винятків, /health
│       ├── dependencies.py                 # DI-провайдери для Session та сервісів
│       └── routers/
│           ├── __init__.py
│           ├── users.py                    # /api/v1/users
│           ├── projects.py                 # /api/v1/projects
│           ├── experiments.py              # /api/v1/experiments
│           ├── runs.py                     # /api/v1/runs
│           ├── models.py                   # /api/v1/model-versions та /api/v1/projects/{id}/models
│           └── analytics.py                # /api/v1/analytics
│
└── tests/
    ├── conftest.py                         # Окрема тестова БД, запуск міграцій, очищення таблиць, фабрики
    ├── unit/
    │   ├── test_validators.py              # Перевірка NaN/Inf, дат, ключів параметрів і метрик
    │   ├── test_stage_transitions.py       # Перевірка матриці переходів стадій моделі
    │   └── test_schemas.py                 # Валідація Pydantic-схем
    └── integration/
        ├── test_log_completed_run.py       # Транзакційне створення, версіонування, ROLLBACK при помилках
        ├── test_promote_model_version.py   # Переходи стадій, заборона для failed/running, конкурентний race-condition тест
        ├── test_deletions.py               # Soft delete + фільтрація, Hard delete CASCADE + RESTRICT
        ├── test_simple_queries.py          # 3 прості SELECT-запити з фільтрами, ILIKE, сортуванням, пагінацією
        ├── test_analytics_queries.py       # 3 аналітичні запити, edge cases (нічиї у DENSE_RANK, HAVING < 3, ковзне вікно)
        └── test_api.py                     # Перевірка REST-ендпоінтів і мапінгу помилок через TestClient
```

---

## 3. Контракти бази даних

### 3.1. Принципи проєктування (3НФ)
- Усі 8 таблиць приведені до третьої нормальної форми: відсутні повторювані групи, складені колонки та JSONB-поля.
- Параметри запуску та часові ряди метрик винесені у власні таблиці `run_params` і `run_metrics` з природними унікальними ключами.
- Усі часові мітки зберігаються у типі `TIMESTAMPTZ` (UTC).
- Для первинних ключів використовується `BIGINT GENERATED BY DEFAULT AS IDENTITY`.
- Для перевірки скінченності чисел з рухомою комою на рівні PostgreSQL явно виключаються `'NaN'`, `'Infinity'` та `'-Infinity'` (оскільки у PostgreSQL `'NaN'::double precision >= 0` повертає `TRUE`).

### 3.2. Таблиці

#### 1. `users`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор користувача |
| `username` | `VARCHAR(64)` | `NOT NULL, UNIQUE, CHECK (LENGTH(TRIM(username)) > 0)` | Унікальний логін |
| `email` | `VARCHAR(255)` | `NOT NULL, UNIQUE, CHECK (POSITION('@' IN email) > 1)` | Електронна пошта |
| `role` | `VARCHAR(32)` | `NOT NULL, DEFAULT 'ml_engineer', CHECK (role IN ('admin', 'ml_engineer', 'viewer'))` | Роль у системі |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час створення |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Мітка soft delete |

#### 2. `projects`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор проєкту |
| `name` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(name)) > 0)` | Назва проєкту |
| `description` | `TEXT` | `NULL` | Опис проєкту |
| `owner_id` | `BIGINT` | `NOT NULL, FK -> users(id) ON DELETE RESTRICT` | Власник проєкту |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час створення |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Мітка soft delete |

#### 3. `experiments`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор експерименту |
| `project_id` | `BIGINT` | `NOT NULL, FK -> projects(id) ON DELETE CASCADE` | Проєкт-власник |
| `name` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(name)) > 0)` | Назва експерименту |
| `hypothesis` | `TEXT` | `NULL` | Сформульована гіпотеза |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час створення |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Мітка soft delete |

#### 4. `runs`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор запуску |
| `experiment_id` | `BIGINT` | `NOT NULL, FK -> experiments(id) ON DELETE CASCADE` | Експеримент |
| `author_id` | `BIGINT` | `NOT NULL, FK -> users(id) ON DELETE RESTRICT` | Автор запуску |
| `name` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(name)) > 0)` | Назва запуску |
| `status` | `VARCHAR(16)` | `NOT NULL, CHECK (status IN ('running', 'completed', 'failed', 'killed'))` | Статус виконання |
| `duration_sec` | `DOUBLE PRECISION` | `NULL, CHECK (duration_sec >= 0 AND duration_sec <> 'NaN'::double precision AND duration_sec <> 'Infinity'::double precision)` | Тривалість у секундах |
| `started_at` | `TIMESTAMPTZ` | `NOT NULL` | Час початку |
| `ended_at` | `TIMESTAMPTZ` | `NULL` | Час завершення |

Табличне обмеження `runs`:
- `CONSTRAINT chk_runs_ended_after_started CHECK (ended_at IS NULL OR ended_at >= started_at)`

#### 5. `run_params`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор параметра |
| `run_id` | `BIGINT` | `NOT NULL, FK -> runs(id) ON DELETE CASCADE` | Запуск |
| `param_key` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(param_key)) > 0)` | Назва гіперпараметра |
| `param_value` | `VARCHAR(512)` | `NOT NULL` | Значення параметра |

Табличне обмеження `run_params`:
- `CONSTRAINT uq_run_params_run_key UNIQUE (run_id, param_key)`

#### 6. `run_metrics`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор запису метрики |
| `run_id` | `BIGINT` | `NOT NULL, FK -> runs(id) ON DELETE CASCADE` | Запуск |
| `metric_key` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(metric_key)) > 0)` | Назва метрики |
| `metric_value` | `DOUBLE PRECISION` | `NOT NULL, CHECK (metric_value <> 'NaN'::double precision AND metric_value <> 'Infinity'::double precision AND metric_value <> '-Infinity'::double precision)` | Числове значення метрики |
| `step` | `INTEGER` | `NOT NULL, DEFAULT 0, CHECK (step >= 0)` | Крок або епоха навчання |
| `recorded_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час фіксації метрики |

Табличне обмеження `run_metrics`:
- `CONSTRAINT uq_run_metrics_run_key_step UNIQUE (run_id, metric_key, step)`

#### 7. `registered_models`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор моделі в реєстрі |
| `project_id` | `BIGINT` | `NOT NULL, FK -> projects(id) ON DELETE CASCADE` | Проєкт |
| `name` | `VARCHAR(128)` | `NOT NULL, CHECK (LENGTH(TRIM(name)) > 0)` | Назва моделі в межах проєкту |
| `description` | `TEXT` | `NULL` | Опис моделі |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час реєстрації |

Табличне обмеження `registered_models`:
- `CONSTRAINT uq_registered_models_project_name UNIQUE (project_id, name)`

#### 8. `model_versions`
| Стовпець | Тип | Обмеження | Опис |
|---|---|---|---|
| `id` | `BIGINT` | `PRIMARY KEY GENERATED BY DEFAULT AS IDENTITY` | Ідентифікатор версії |
| `registered_model_id` | `BIGINT` | `NOT NULL, FK -> registered_models(id) ON DELETE CASCADE` | Зареєстрована модель |
| `run_id` | `BIGINT` | `NOT NULL, FK -> runs(id) ON DELETE RESTRICT` | Запуск, з якого отримано артефакт |
| `version` | `INTEGER` | `NOT NULL, CHECK (version > 0)` | Номер версії (1, 2, 3...) |
| `stage` | `VARCHAR(16)` | `NOT NULL, DEFAULT 'none', CHECK (stage IN ('none', 'staging', 'production', 'archived'))` | Стадія життєвого циклу |
| `artifact_uri` | `VARCHAR(1024)` | `NOT NULL, CHECK (LENGTH(TRIM(artifact_uri)) > 0)` | Шлях або URI до артефакту |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час створення версії |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT NOW()` | Час останньої зміни стадії |

Табличне обмеження `model_versions`:
- `CONSTRAINT uq_model_versions_model_version UNIQUE (registered_model_id, version)`

### 3.3. Індекси (`migrations/002_indexes.sql`)

Обов'язкові індекси з технічного завдання:
1. `CREATE INDEX idx_runs_experiment_status ON runs (experiment_id, status);`
   Призначення: фільтрація ранів експерименту за статусом та агрегації в аналітичних запитах.
2. `CREATE INDEX idx_run_metrics_key_value ON run_metrics (metric_key, metric_value DESC);`
   Призначення: пошук найкращих значень метрики та лідерборд.
3. `CREATE INDEX idx_experiments_active ON experiments (project_id) WHERE deleted_at IS NULL;`
   Призначення: швидкий вибір активних експериментів проєкту без сканування видалених рядків.
4. `CREATE UNIQUE INDEX uq_single_prod_version ON model_versions (registered_model_id) WHERE stage = 'production';`
   Призначення: гарантія наявності не більше однієї `production`-версії для кожної моделі на рівні PostgreSQL.

Додатковий допоміжний індекс на зовнішній ключ:
5. `CREATE INDEX idx_model_versions_run_id ON model_versions (run_id);`
   Призначення: швидка перевірка обмеження `ON DELETE RESTRICT` при видаленні рядків з `runs` без повного сканування `model_versions`.

---

## 4. Контракт доменних винятків (`src/exceptions.py`)

Базовий клас:
```python
class MicroFlowError(Exception):
    code: str = "microflow_error"
    http_status: int = 500

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}
```

Ієрархія та мапінг на HTTP-коди:

| Виняток | Батьківський клас | `code` | HTTP | Коли викидається |
|---|---|---|---|---|
| `EntityNotFoundError` | `MicroFlowError` | `entity_not_found` | 404 | Базовий для відсутніх сутностей |
| `UserNotFoundError` | `EntityNotFoundError` | `user_not_found` | 404 | Користувача не знайдено |
| `ProjectNotFoundError` | `EntityNotFoundError` | `project_not_found` | 404 | Проєкт не знайдено або вже soft-deleted |
| `ExperimentNotFoundError` | `EntityNotFoundError` | `experiment_not_found` | 404 | Експеримент не знайдено або вже soft-deleted |
| `RunNotFoundError` | `EntityNotFoundError` | `run_not_found` | 404 | Ран не знайдено |
| `RegisteredModelNotFoundError` | `EntityNotFoundError` | `registered_model_not_found` | 404 | Зареєстровану модель не знайдено |
| `ModelVersionNotFoundError` | `EntityNotFoundError` | `model_version_not_found` | 404 | Версію моделі не знайдено |
| `DomainValidationError` | `MicroFlowError` | `validation_error` | 422 | Базовий для порушень бізнес-валідації |
| `InactiveEntityError` | `DomainValidationError` | `inactive_entity` | 422 | Спроба використати soft-deleted автора, проєкт або експеримент |
| `InvalidMetricValueError` | `DomainValidationError` | `invalid_metric_value` | 422 | Значення `NaN`/`Inf`/`-Inf`, від'ємний `step` або дублікат `(metric_key, step)` у пакеті |
| `InvalidParamError` | `DomainValidationError` | `invalid_param` | 422 | Порожній `param_key` або дублікат `param_key` у пакеті |
| `InvalidTimestampError` | `DomainValidationError` | `invalid_timestamp` | 422 | `ended_at < started_at` або від'ємна/нескінченна `duration_sec` |
| `ConflictError` | `MicroFlowError` | `conflict` | 409 | Базовий для конфліктів стану і цілісності |
| `DuplicateEntityError` | `ConflictError` | `duplicate_entity` | 409 | Порушення `UNIQUE` обмеження (SQLSTATE `23505`) |
| `InvalidStageTransitionError` | `ConflictError` | `invalid_stage_transition` | 409 | Недозволений перехід стадії (наприклад `none -> production` або перехід з `archived`) |
| `RunNotEligibleForPromotionError` | `ConflictError` | `run_not_eligible` | 409 | Спроба перевести в `staging`/`production` модель з рану зі статусом `failed`, `running` або `killed` |
| `RunLinkedToModelError` | `ConflictError` | `run_linked_to_model` | 409 | Спроба hard delete рану, на який посилається `model_versions` (SQLSTATE `23503`) |
| `ConcurrentModificationError` | `ConflictError` | `concurrent_modification` | 409 | Конфлікт паралельної модифікації на рівні БД |

---

## 5. Контракти сервісів (`src/services/`)

Усі сервіси приймають `sqlalchemy.orm.Session` через конструктор (DI), керують межами транзакцій і працюють з репозиторіями.

### 5.1. `src/services/validators.py` (чисті функції)
- `ALLOWED_STAGE_TRANSITIONS: dict[str, set[str]]`:
  - `'none'`: `{'staging', 'archived'}`
  - `'staging'`: `{'production', 'archived'}`
  - `'production'`: `{'archived'}`
  - `'archived'`: `set()`
- `validate_stage_transition(current_stage: str, target_stage: str) -> None`
  Перевіряє, чи входить `target_stage` у `ALLOWED_STAGE_TRANSITIONS[current_stage]`. Інакше кидає `InvalidStageTransitionError`.
- `validate_run_timestamps(started_at: datetime, ended_at: datetime | None, duration_sec: float | None) -> float | None`
  Перевіряє `ended_at >= started_at`, перевіряє `math.isfinite(duration_sec)` і `duration_sec >= 0`. Якщо `ended_at` заданий, а `duration_sec is None`, обчислює `(ended_at - started_at).total_seconds()`.
- `validate_run_params(params: Sequence[RunParamIn]) -> None`
  Перевіряє непорожні ключі та відсутність дублікатів `param_key`.
- `validate_run_metrics(metrics: Sequence[RunMetricIn]) -> None`
  Перевіряє непорожні ключі, `math.isfinite(metric_value)`, `step >= 0` та відсутність дублікатів `(metric_key, step)`.

### 5.2. `RunService` (`src/services/run_service.py`)

1. **`log_completed_run(payload: LogCompletedRunRequest) -> RunDetailRead`** (Комплексне створення)
   - Вхід: `experiment_id`, `author_id`, `name`, `started_at`, `ended_at`, `duration_sec` (опціонально), `params: list[RunParamIn]`, `metrics: list[RunMetricIn]`, `register_model: RegisterModelInput | None`.
   - Алгоритм в одній транзакції:
     1. Валідація дат, `duration_sec`, `params`, `metrics` через `validators.py`.
     2. Перевірка, що експеримент існує та активний (`experiments.deleted_at IS NULL`), а його проєкт також активний (`projects.deleted_at IS NULL`). Якщо не знайдено - `ExperimentNotFoundError`; якщо позначено видаленим - `InactiveEntityError`.
     3. Перевірка, що автор існує та активний (`users.deleted_at IS NULL`). Якщо не знайдено - `UserNotFoundError`; якщо видалений - `InactiveEntityError`.
     4. Вставка `Run` (`status='completed'`) з `flush()`.
     5. Пакетна вставка `run_params` (якщо список не порожній) через `insert(RunParam)`.
     6. Пакетна вставка `run_metrics` (якщо список не порожній) через `insert(RunMetric)`.
     7. Якщо `register_model` передано:
        - Вставка у `registered_models` через `INSERT ... ON CONFLICT (project_id, name) DO NOTHING`, після чого `SELECT ... FROM registered_models WHERE project_id = :pid AND name = :name FOR UPDATE` (гарантує серіалізацію генерації версій навіть при паралельному створенні нової моделі).
        - Обчислення `next_version = COALESCE(MAX(version), 0) + 1` для цього `registered_model_id`.
        - Вставка `ModelVersion(registered_model_id=..., run_id=run.id, version=next_version, stage='none', artifact_uri=...)`.
     8. При будь-якій помилці (`DomainValidationError`, `EntityNotFoundError`, `IntegrityError`, інша помилка БД) виконується повний `ROLLBACK` транзакції.
     9. Повертається повний `RunDetailRead` (включно з `author_username`, `params`, `metrics`, `model_versions`).

2. **`list_experiment_runs(experiment_id: int, status: str | None = None, min_duration_sec: float | None = None, max_duration_sec: float | None = None, sort_by: str = "started_at", sort_order: str = "desc", limit: int = 20, offset: int = 0) -> PaginatedResponse[RunListItem]`** (Простий SELECT #2)
   - Перевіряє, що експеримент існує та активний (разом із проєктом).
   - Виконує JOIN `runs` + `experiments` + `projects` + `users`, фільтрацію за `status`, діапазоном `duration_sec`, сортування за білим списком колонок (`started_at`, `duration_sec`, `name`, `id`), пагінацію `LIMIT/OFFSET` та підрахунок `total`.

3. **`get_run_detail(run_id: int) -> RunDetailRead`**
   - Повертає повні дані рану зі зв'язками (`params`, `metrics`, `model_versions`) для активного експерименту/проєкту.

4. **`hard_delete_run(run_id: int) -> None`** (Hard delete)
   - Перевіряє існування рану (`RunNotFoundError`).
   - Виконує фізичний `DELETE FROM runs WHERE id = :run_id`.
   - `run_params` і `run_metrics` видаляються каскадно на рівні PostgreSQL (`ON DELETE CASCADE`).
   - Якщо на ран посилається запис у `model_versions`, перехоплює `IntegrityError` (SQLSTATE `23503`, `ON DELETE RESTRICT`), робить `ROLLBACK` і кидає `RunLinkedToModelError`.

### 5.3. `ModelRegistryService` (`src/services/model_registry_service.py`)

1. **`promote_model_version(version_id: int, target_stage: str) -> PromoteStageResponse`** (Оновлення з race-condition захистом)
   - Алгоритм в одній транзакції:
     1. Знаходить `model_version` за `version_id` для визначення `registered_model_id` (інакше `ModelVersionNotFoundError`).
     2. Блокує батьківський рядок у `registered_models` через `SELECT id FROM registered_models WHERE id = :model_id FOR UPDATE`.
     3. Повторно перечитує `model_version` і пов'язаний `run` вже під блокуванням (захист від застарілих даних при паралельних запитах).
     4. Викликає `validate_stage_transition(current_stage, target_stage)` (кидає `InvalidStageTransitionError` при порушенні `none -> staging -> production -> archived`).
     5. Якщо `target_stage in ('staging', 'production')` і `run.status != 'completed'`, кидає `RunNotEligibleForPromotionError`.
     6. Якщо `target_stage == 'production'`:
        - Переводить поточну `production`-версію цієї моделі в `'archived'` (`UPDATE model_versions SET stage = 'archived', updated_at = NOW() WHERE registered_model_id = :model_id AND stage = 'production' AND id <> :version_id RETURNING id`) і виконує `flush()`.
     7. Оновлює цільову версію (`UPDATE model_versions SET stage = :target_stage, updated_at = NOW() WHERE id = :version_id`).
     8. Комітить транзакцію і повертає оновлену `ModelVersionRead` + `archived_previous_version_id: int | None`.

2. **`list_project_models(project_id: int, search: str | None = None, sort_by: str = "created_at", sort_order: str = "desc", limit: int = 20, offset: int = 0) -> PaginatedResponse[ProjectModelSummary]`** (Простий SELECT #3)
   - Перевіряє активність проєкту (`ProjectNotFoundError`).
   - Виконує `SELECT` з `registered_models` з `LEFT JOIN model_versions` (умова `stage = 'production'`) та `LEFT JOIN runs` (для отримання `run_name` та `run_status`). Якщо production-версії ще немає, поля `production_version` дорівнюють `None`.

### 5.4. `ExperimentService` (`src/services/experiment_service.py`)

1. **`create_experiment(project_id: int, payload: ExperimentCreate) -> ExperimentRead`**
   - Перевіряє, що проєкт існує та активний (`projects.deleted_at IS NULL`).
2. **`list_project_experiments(project_id: int, search: str | None = None, created_after: datetime | None = None, sort_by: str = "created_at", sort_order: str = "desc", limit: int = 20, offset: int = 0) -> PaginatedResponse[ExperimentListItem]`** (Простий SELECT #1)
   - Перевіряє активність проєкту.
   - Виконує `JOIN` з `projects` і `users` (власник проєкту), фільтрацію `e.deleted_at IS NULL AND p.deleted_at IS NULL`, регістронезалежний пошук `ILIKE` по `e.name` та `e.hypothesis`, сортування за білим списком (`created_at`, `name`, `id`), пагінацію `LIMIT/OFFSET`.
3. **`soft_delete_experiment(experiment_id: int) -> None`** (Soft delete)
   - Встановлює `deleted_at = NOW()` для активного експерименту; якщо не знайдено або вже видалено - `ExperimentNotFoundError`.

### 5.5. `ProjectService` (`src/services/project_service.py`)

1. **`create_project(payload: ProjectCreate) -> ProjectRead`**
   - Перевіряє, що `owner_id` існує та активний (`users.deleted_at IS NULL`).
2. **`list_projects(owner_id: int | None = None, search: str | None = None, limit: int = 20, offset: int = 0) -> PaginatedResponse[ProjectRead]`**
   - Повертає тільки активні проєкти (`deleted_at IS NULL`).
3. **`soft_delete_project(project_id: int) -> None`** (Soft delete)
   - В одній транзакції виставляє `projects.deleted_at = NOW()` та `experiments.deleted_at = NOW()` для всіх активних експериментів цього проєкту.

### 5.6. `UserService` (`src/services/user_service.py`)

1. **`create_user(payload: UserCreate) -> UserRead`**
   - Створює користувача; перехоплює `IntegrityError` (23505) і кидає `DuplicateEntityError`.
2. **`list_users(limit: int = 50, offset: int = 0) -> PaginatedResponse[UserRead]`**
   - Повертає активних користувачів (`deleted_at IS NULL`).

### 5.7. `AnalyticsService` (`src/services/analytics_service.py`)

1. **`get_experiment_leaderboard(project_id: int, metric_key: str, higher_is_better: bool = True, top_n: int = 3) -> list[LeaderboardEntry]`** (Аналітичний запит #1)
   - Перевіряє активність проєкту.
   - CTE `run_best_metrics` (JOIN `projects`, `experiments`, `runs`, `run_metrics`, `users`; агрегація `MAX` або `MIN` по `metric_value` для завершених ранів активних експериментів) -> CTE `ranked_runs` з `DENSE_RANK() OVER (PARTITION BY experiment_id ORDER BY best_metric_value DESC/ASC)` -> фільтр `rank_in_experiment <= :top_n`.
   - Повертає: `experiment_id`, `experiment_name`, `run_id`, `run_name`, `author_username`, `metric_key`, `best_metric_value`, `rank_in_experiment`.

2. **`get_metric_progress(experiment_id: int, metric_key: str) -> list[MetricProgressPoint]`** (Аналітичний запит #2)
   - Перевіряє активність експерименту (і його проєкту).
   - CTE `run_final_metrics`: для кожного завершеного рану експерименту береться значення `metric_value` на останньому кроці (`DISTINCT ON (r.id) ... ORDER BY r.id, rm.step DESC`).
   - Зовнішній запит у хронологічному порядку (`ORDER BY started_at ASC, run_id ASC`) обчислює:
     - `previous_value`: `LAG(metric_value) OVER (...)`
     - `delta_from_prev`: `metric_value - LAG(metric_value) OVER (...)`
     - `rolling_avg_3`: `AVG(metric_value) OVER (... ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`
   - Повертає: `run_id`, `run_name`, `started_at`, `final_step`, `metric_value`, `previous_value`, `delta_from_prev`, `rolling_avg_3`.

3. **`get_projects_performance_summary(min_runs: int = 3) -> list[ProjectPerformanceItem]`** (Аналітичний запит #3)
   - CTE `project_deployments`: окремо підраховує кількість `production`-версій і загальну кількість версій моделей по кожному `project_id` (щоб уникнути дублювання рядків `runs` при підрахунку `SUM`/`AVG` часу).
   - Основний запит об'єднує `projects`, `users`, `experiments`, `runs` і `LEFT JOIN project_deployments`, фільтрує активні проєкти й експерименти (`deleted_at IS NULL`), групує за проєктом (`GROUP BY`) з `HAVING COUNT(r.id) >= :min_runs`.
   - Обчислює `total_runs`, `completed_runs`, `failed_runs`, `success_rate_pct` через `COUNT(*) FILTER (WHERE r.status = 'completed')`, `total_duration_sec`, `avg_duration_sec`, `prod_models_count`.

---

## 6. Контракти API-ендпоінтів (`src/api/`)

Базовий префікс: `/api/v1`. Усі помилки повертаються у єдиному форматі `ErrorResponse`:
```json
{
  "error": {
    "code": "run_linked_to_model",
    "message": "Cannot hard-delete run 42 because it is referenced by registered model versions",
    "details": {"run_id": 42}
  }
}
```

### Таблиця ендпоінтів

| Метод | Шлях | Опис | Статуси |
|---|---|---|---|
| `GET` | `/health` | Перевірка доступності сервісу та БД (`SELECT 1`) | 200, 503 |
| `POST` | `/api/v1/users` | Створення користувача | 201, 409, 422 |
| `GET` | `/api/v1/users` | Список активних користувачів | 200 |
| `POST` | `/api/v1/projects` | Створення проєкту | 201, 404, 422 |
| `GET` | `/api/v1/projects` | Список активних проєктів (`owner_id`, `search`, `limit`, `offset`) | 200 |
| `DELETE` | `/api/v1/projects/{project_id}` | Soft delete проєкту та його активних експериментів | 204, 404 |
| `POST` | `/api/v1/projects/{project_id}/experiments` | Створення експерименту в проєкті | 201, 404, 422 |
| `GET` | `/api/v1/projects/{project_id}/experiments` | Простий SELECT #1: активні експерименти (`search`, `created_after`, `sort_by`, `sort_order`, `limit`, `offset`) | 200, 404 |
| `DELETE` | `/api/v1/experiments/{experiment_id}` | Soft delete експерименту | 204, 404 |
| `GET` | `/api/v1/experiments/{experiment_id}/runs` | Простий SELECT #2: рани експерименту (`status`, `min_duration_sec`, `max_duration_sec`, `sort_by`, `sort_order`, `limit`, `offset`) | 200, 404 |
| `POST` | `/api/v1/runs/log-completed` | Комплексне створення: ран + параметри + метрики + опціональна версія моделі | 201, 404, 409, 422 |
| `GET` | `/api/v1/runs/{run_id}` | Повна інформація про ран з параметрами, метриками та версіями моделей | 200, 404 |
| `DELETE` | `/api/v1/runs/{run_id}` | Hard delete рану (CASCADE params/metrics; 409 якщо прив'язаний до `model_versions`) | 204, 404, 409 |
| `GET` | `/api/v1/projects/{project_id}/models` | Простий SELECT #3: реєстр моделей проєкту з поточною production-версією (`search`, `sort_by`, `sort_order`, `limit`, `offset`) | 200, 404 |
| `PATCH` | `/api/v1/model-versions/{version_id}/stage` | Атомарне переведення стадії моделі з `FOR UPDATE` (`{"target_stage": "staging" \| "production" \| "archived"}`) | 200, 404, 409, 422 |
| `GET` | `/api/v1/analytics/projects/{project_id}/leaderboard` | Аналітика #1: Топ-N ранів по експериментах (`metric_key`, `higher_is_better=true`, `top_n=3`) | 200, 404, 422 |
| `GET` | `/api/v1/analytics/experiments/{experiment_id}/progress` | Аналітика #2: Delta tracking + rolling avg 3 (`metric_key`) | 200, 404, 422 |
| `GET` | `/api/v1/analytics/projects/performance` | Аналітика #3: зведення продуктивності проєктів (`min_runs=3`) | 200, 422 |

Примітка щодо безпеки SQL:
- Усі значення параметрів передаються виключно через bind-параметри SQLAlchemy (`:param`), без конкатенації рядків або f-strings у SQL.
- Імена колонок для `ORDER BY` і напрямки сортування (`ASC`/`DESC`) проходять через суворий allowlist-словник у коді.

---

## 7. План реалізації по кроках

### Крок 1. Інфраструктура та конфігурація проєкту
- Створити `pyproject.toml`, `.gitignore`, `.env.example`, `Dockerfile`, `docker-compose.yml` (PostgreSQL 16 з основною БД `microflow` та окремою тестовою БД `microflow_test`, volume для даних, healthcheck, контейнер додатку).
- Реалізувати `src/config.py`, `src/database.py`, `src/exceptions.py`.

### Крок 2. SQL-міграції та ORM-моделі
- Написати `migrations/001_initial_schema.sql` (8 таблиць, обмеження 3НФ, CHECK, UNIQUE, FK CASCADE/RESTRICT).
- Написати `migrations/002_indexes.sql` (усі 4 обов'язкові індекси + `idx_model_versions_run_id`).
- Реалізувати `scripts/migrate.py` для ідемпотентного застосування міграцій.
- Реалізувати ORM-моделі у `src/models/` відповідно до схеми.

### Крок 3. Pydantic-схеми та чисті валідатори
- Реалізувати DTO у `src/schemas/`.
- Реалізувати чисті функції валідації у `src/services/validators.py`.
- Написати юніт-тести `tests/unit/` і перевірити їх виконання.

### Крок 4. Репозиторії та прості/аналітичні SQL-запити
- Реалізувати репозиторії `user`, `project`, `experiment`, `run`, `model_registry`, `analytics`.
- Переконатися, що всі прості SELECT (3 шт.) та аналітичні запити (3 шт.) повністю параметризовані й коректно фільтрують `deleted_at IS NULL`.

### Крок 5. Бізнес-логіка сервісів
- Реалізувати `UserService`, `ProjectService`, `ExperimentService`, `RunService` (`log_completed_run`, `hard_delete_run`), `ModelRegistryService` (`promote_model_version` з `SELECT ... FOR UPDATE`), `AnalyticsService`.
- Забезпечити коректний `ROLLBACK` та перетворення винятків PostgreSQL (`IntegrityError`) у доменні помилки.

### Крок 6. FastAPI-шар та демо-дані
- Реалізувати роутери в `src/api/routers/`, DI в `src/api/dependencies.py` та централізовану обробку доменних винятків у `src/api/main.py`.
- Написати `scripts/seed.sql` з реалістичними даними (кілька користувачів, проєктів, експериментів, серії ранів з параметрами/метриками та версіями моделей), щоб усі 3 аналітичні запити давали змістовний результат у Swagger UI.

### Крок 7. Інтеграційне тестування
- Налаштувати `tests/conftest.py` з ізоляцією тестів на окремій тестовій БД (`microflow_test`).
- Написати інтеграційні тести для всіх сценаріїв:
  - `test_log_completed_run.py` (включно з перевіркою повного `ROLLBACK` при збої та відсутністю часткових даних);
  - `test_promote_model_version.py` (включно з багатопотоковим race-condition тестом на двох незалежних сесіях);
  - `test_deletions.py` (soft delete + фільтрація, hard delete CASCADE + `RunLinkedToModelError`);
  - `test_simple_queries.py`;
  - `test_analytics_queries.py`;
  - `test_api.py`.
- Запустити `pytest` (перевірити покриття та проходження всіх тестів) і перевірити підняття через Docker Compose.

### Крок 8. Документація українською мовою
- Написати `README.md` (опис, стек, налаштування, запуск через Docker, запуск тестів, структура, приклади API).
- Написати `docs/schema.md` (Mermaid ERD, детальний опис 8 таблиць, обґрунтування 3НФ та стратегії індексування).
- Написати `docs/queries.md` (усі 3 прості та 3 аналітичні запити з бізнес-питаннями, SQL, поясненням та прикладами виводу).
- Написати `docs/architecture.md` (шари системи, транзакції та захист від race conditions).
