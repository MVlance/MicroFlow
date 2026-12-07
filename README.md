# MicroFlow

**MicroFlow** - натхненна бібліотекою MLflow backend-система, яка веде реєстр моделей та допомагає з трекінгом ML-експериментів.

MicroFlow допомагає ML-інженерам з двома задачами:
1. **Трекінг експериментів:** фіксує проєкти (`projects`), гіпотези (`experiments`), запуски навчання (`runs`), їхні гіперпараметри (`run_params`) та метрики (`run_metrics`) із прив'язкою до авторів (`users`).
2. **Реєстр моделей:** контроль версій моделей (`registered_models`, `model_versions`), реалізує переходи між стадіями (`none -> staging -> production -> archived`) із захистом від race conditions та гарантує наявність тільки одної production-версії на модель.

## Технологічний стек

| Компонент | Технологія / версія |
|---|---|
| Мова | Python 3.12|
| База даних | PostgreSQL 16|
| ORM та SQL | SQLAlchemy 2.0|
| Валідація DTO | Pydantic v2|
| REST API / ASGI | FastAPI, Uvicorn |
| Тестування | pytest, pytest-cov, httpx|
| Контейнеризація | Docker, Docker Compose |
| Міграції | Чистий SQL у `migrations/` + пітонівський скрипт для міграцій `scripts/migrate.py` |

## Як запустити

### Варіант 1. Запуск через Docker Compose

1. Скопіюйте шаблон змінних середовища (у `docker-compose.yml` вже є значення за замовчуванням):
   ```bash
   cp .env.example .env
   ```

2. Зберіть і запустіть сервіси `db` та `app`:
   ```bash
   docker compose up --build -d
   ```
   При першому старті `db` автоматично виконає `scripts/init-test-db.sql` і створить окрему тестову БД `microflow_test` поряд з основною `microflow`. Після проходження healthcheck, сервіс `app` автоматично застосує міграції `scripts/migrate.py` і запустить uvicorn на порту 8000.

3. Завантажте демо-дані (3 користувачі, 3 проєкти, 6 експериментів, 36 ранів, 96 параметрів, 64 метрики, 5 моделей, 9 версій):
   ```bash
   docker compose exec -T db psql -U microflow -d microflow < scripts/seed.sql
   ```

4. Запускайте сервіс та відкрийте документацію:
   - Перевірка стану: `http://localhost:8000/health` (якщо все добре - то `{"status":"ok","database":"ok"}`)
   - Swagger UI: http://localhost:8000/docs

### Варіант 2. Локальна розробка з `.venv`

1. Створіть віртуальне середовище .venv та встановіть проєкт з dev-залежностями:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

2. Підніміть лише PostgreSQL:
   ```bash
   docker compose up -d db --wait
   ```

3. Застосуйте SQL-міграції до основної та тестової баз:
   ```bash
   python scripts/migrate.py
   python scripts/migrate.py postgresql://microflow:microflow@localhost:5432/microflow_test
   ```

4. Завантажте демо-дані в `microflow` та запустіть локальний сервер:
   ```bash
   docker compose exec -T db psql -U microflow -d microflow < scripts/seed.sql
   uvicorn src.api.main:app --reload
   ```

## Запуск тестів

Перед запуском інтеграційних тестів треба переконатися, що контейнер `db` запущений (`docker compose up -d db --wait`). Інтеграційні тести працюють тільки проти тестової БД.

- Лише юніт-тести (не потребують підключення до PostgreSQL):
  ```bash
  pytest tests/unit -v
  ```
- Повний набір тестів із звітом покриття cov-report:
  ```bash
  pytest -v --cov=src --cov-report=term-missing
  ```
    Якщо ця команда видає помилку, то запускайте наступним чином (напряму через .venv):
    ```bash
    .venv/bin/pytest -v --cov=src --cov-report=term-missing
    ```

- Окремі інтеграційні тести (можна перевірити, наприклад, FOR UPDATE):
  ```bash
  pytest tests/integration/test_promote_model_version.py -v
  ```

Результат прогону повинен виводити **90 passed** (64 юніт-тести + 26 інтеграційних тестів), покриття `src/` складає 95%, 1209 інструкцій, 62 пропущено.

## Зведена таблиця REST-ендпоінтів

Усі ендпоінти мають префікс `/api/v1`. Помилки повертаються у форматі `ErrorResponse` (`{"error": {"code": "...", "message": "...", "details": {...}}}`).

| Method | Path | Status | Призначення |
|---|---|---|---|
| `GET` | `/health` | 200, 503 | Перевірка доступності сервісу та БД |
| `POST` | `/api/v1/users` | 201, 409, 422 | Створення користувача |
| `GET` | `/api/v1/users` | 200 | Список активних користувачів|
| `POST` | `/api/v1/projects` | 201, 404, 409, 422 | Створення проєкту |
| `GET` | `/api/v1/projects` | 200 | Список активних проєктів |
| `DELETE` | `/api/v1/projects/{project_id}` | 204, 404 | Soft delete проєкту та його активних експериментів |
| `POST` | `/api/v1/projects/{project_id}/experiments` | 201, 404, 409, 422 | Створення експерименту в проєкті |
| `GET` | `/api/v1/projects/{project_id}/experiments` | 200, 404, 422 | Простий SELECT #1: активні експерименти |
| `DELETE` | `/api/v1/experiments/{experiment_id}` | 204, 404 | Soft delete експерименту |
| `GET` | `/api/v1/experiments/{experiment_id}/runs` | 200, 404, 422 | Простий SELECT #2: рани експерименту |
| `POST` | `/api/v1/runs/log-completed` | 201, 404, 409, 422 | Створення рану з параметрами, метриками та версією моделі |
| `GET` | `/api/v1/runs/{run_id}` | 200, 404 | Деталі рану з параметрами, метриками та версіями моделей |
| `DELETE` | `/api/v1/runs/{run_id}` | 204, 404, 409 | Hard delete рану (CASCADE параметрів та метрик) |
| `GET` | `/api/v1/projects/{project_id}/models` | 200, 404, 422 | Простий SELECT #3: реєстр моделей проєкту з поточною production-версією |
| `PATCH` | `/api/v1/model-versions/{version_id}/stage` | 200, 404, 409, 422 | Переведення стадії моделі (наприклад, з production в archived)|
| `GET` | `/api/v1/analytics/projects/{project_id}/leaderboard` | 200, 404, 422 | Аналітика #1: топ ранів по експериментах (DENSE_RANK) |
| `GET` | `/api/v1/analytics/experiments/{experiment_id}/progress` | 200, 404, 422 | Аналітика #2: дельта метрики (LAG) та ковзне середнє по 3 ранах |
| `GET` | `/api/v1/analytics/projects/performance` | 200, 422 | Аналітика #3: продуктивність проєктів |

### Приклади запитів

Запис завершеного рану з параметрами, метриками та реєстрацією нової версії моделі:
```bash
curl -s -X POST http://localhost:8000/api/v1/runs/log-completed \
  -H "Content-Type: application/json" \
  -d '{
    "experiment_id": 1,
    "author_id": 1,
    "name": "lgbm-lag30d-lr002",
    "started_at": "2026-10-20T10:00:00Z",
    "ended_at": "2026-10-20T10:07:00Z",
    "params": [{"param_key": "learning_rate", "param_value": "0.02"}],
    "metrics": [{"metric_key": "pr_auc", "metric_value": 0.892, "step": 1}],
    "register_model": {
      "name": "fraud-scorer-eu",
      "artifact_uri": "s3://ml-artifacts/card-fraud/lgbm-v4/model.txt"
    }
  }'
```

Отримання лідерборду експериментів проєкту 1 за метрикою pr_auc:
```bash
curl -s "http://localhost:8000/api/v1/analytics/projects/1/leaderboard?metric_key=pr_auc&top_n=3"
```

## Структура проєкту

```text
microflow/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── .env.example
├── .gitignore
├── README.md
├── docs/
│   ├── schema.md                           # ERD, опис 8 таблиць, 3НФ та індексування
│   ├── queries.md                          # 3 прості SELECT і 3 аналітичні запити з виводом
│   └── architecture.md                     # Шари, транзакції, блокування, помилки та тестування
├── migrations/
│   ├── 001_initial_schema.sql              # Створення 8 таблиць, PK, FK, UNIQUE та CHECK
│   └── 002_indexes.sql                     # 7 індексів
├── scripts/
│   ├── init-test-db.sql                    # Ініціалізація тестової БД microflow_test у Docker
│   ├── migrate.py                          # пітонівський скрипт SQL-міграцій
│   └── seed.sql                            # Демо-набір даних
├── src/
│   ├── config.py                           # Налаштування з .env
│   ├── database.py                         # Engine, SessionLocal, get_session
│   ├── exceptions.py                       # Ієрархія MicroFlowError exceptions
│   ├── models/                             # ORM-моделі SQLAlchemy (base, user, project, experiment, run, model_registry)
│   ├── schemas/                            # Pydantic DTO (common, user, project, experiment, run, model_registry, analytics)
│   ├── repositories/                       # Шар доступу до даних і SQL (user, project, experiment, run, model_registry, analytics)
│   ├── services/                           # Бізнес-логіка, валідатори та транзакції (_errors, validators + 6 сервісів)
│   └── api/                                # FastAPI (main, dependencies) та 6 роутерів у routers/
└── tests/
    ├── conftest.py                         # fixture для microflow_test, guard на _test, TRUNCATE та фабрики
    ├── unit/                               # 64 модульні тести без БД (test_validators, test_stage_transitions, test_schemas)
    └── integration/                        # 26 інтеграційних тестів (log_completed_run, promote, deletions, simple, analytics, api)
```

### Додаткова документація надана в docs/