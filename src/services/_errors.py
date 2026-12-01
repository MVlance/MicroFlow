from __future__ import annotations

from sqlalchemy.exc import IntegrityError


def pg_error_info(exc: IntegrityError) -> tuple[str | None, str | None]:
    orig = exc.orig
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    diag = getattr(orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    return sqlstate, constraint