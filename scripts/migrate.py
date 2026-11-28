from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
DEFAULT_DATABASE_URL = "postgresql://microflow:microflow@localhost:5432/microflow"


def _normalize_dsn(database_url: str) -> str:
    # psycopg expects standard postgresql:// scheme rather than SQLAlchemy's driver prefix.
    if database_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + database_url.removeprefix("postgresql+psycopg://")
    return database_url


def apply_migrations(
    database_url: str,
    migrations_dir: Path = DEFAULT_MIGRATIONS_DIR,
) -> list[str]:
    """Apply pending SQL migrations in lexical order and return applied filenames."""
    dsn = _normalize_dsn(database_url)
    migration_files = sorted(migrations_dir.glob("*.sql"))
    applied_now: list[str] = []

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT filename FROM schema_migrations")
            already_applied = {row[0] for row in cur.fetchall()}

        for path in migration_files:
            if path.name in already_applied:
                continue
            sql = path.read_text(encoding="utf-8")
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations (filename) VALUES (%s)",
                        (path.name,),
                    )
            applied_now.append(path.name)

    return applied_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply SQL migrations from migrations/.")
    parser.add_argument(
        "database_url",
        nargs="?",
        default=os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL),
        help="PostgreSQL connection URL (defaults to DATABASE_URL env var).",
    )
    parser.add_argument(
        "--migrations-dir",
        type=Path,
        default=DEFAULT_MIGRATIONS_DIR,
        help="Directory containing ordered .sql migration files.",
    )
    args = parser.parse_args(argv)

    applied = apply_migrations(args.database_url, args.migrations_dir)
    if not applied:
        print("migrations up to date")
    else:
        for name in applied:
            print(f"applied {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
