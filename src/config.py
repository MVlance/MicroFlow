from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    test_database_url: str
    sql_echo: bool = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://microflow:microflow@localhost:5432/microflow",
        ),
        test_database_url=os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+psycopg://microflow:microflow@localhost:5432/microflow_test",
        ),
        sql_echo=_parse_bool(os.getenv("SQL_ECHO"), default=False),
    )
