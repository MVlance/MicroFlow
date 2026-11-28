from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.config import get_settings


def create_db_engine(database_url: str | None = None, echo: bool | None = None) -> Engine:
    settings = get_settings()
    return create_engine(
        database_url or settings.database_url,
        echo=settings.sql_echo if echo is None else echo,
        pool_pre_ping=True,
    )


def create_session_factory(bind_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=bind_engine,
        autoflush=False,
        expire_on_commit=False,
    )


engine = create_db_engine()
SessionLocal = create_session_factory(engine)


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
