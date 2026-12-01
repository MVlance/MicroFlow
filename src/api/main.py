from __future__ import annotations

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.dependencies import get_db
from src.api.routers import analytics, experiments, models, projects, runs, users
from src.exceptions import MicroFlowError
from src.schemas import ErrorDetail, ErrorResponse

app = FastAPI(
    title="MicroFlow",
    version="0.1.0",
)


@app.exception_handler(MicroFlowError)
async def handle_domain_error(_request: Request, exc: MicroFlowError) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=exc.code, message=exc.message, details=exc.details),
    )
    return JSONResponse(status_code=exc.http_status, content=body.model_dump())


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    # keep validation error json safe even when pydantic ctx contains raw ValueError instances
    errors = [
        {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
        for err in exc.errors()
    ]
    body = ErrorResponse(
        error=ErrorDetail(
            code="request_validation_error",
            message="Invalid request parameters",
            details={"errors": errors},
        ),
    )
    return JSONResponse(
        status_code=422,
        content=body.model_dump(),
    )


@app.get("/health", tags=["health"])
def healthcheck(db: Session = Depends(get_db)) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "unavailable"},
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "ok", "database": "ok"},
    )


app.include_router(users.router)
app.include_router(projects.router)
app.include_router(experiments.router)
app.include_router(runs.router)
app.include_router(models.router)
app.include_router(analytics.router)