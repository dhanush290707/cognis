"""FastAPI application entrypoint for PlantPulse AI.

Owned by: Member 4 — Backend.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import get_settings
from backend.database import init_db
from backend.routes import (
    alerts_router,
    dashboard_router,
    machines_router,
    recommendations_router,
    simulation_router,
)
from shared.constants import API_PREFIX, APP_NAME, APP_VERSION
from shared.schemas import ErrorResponse, HealthResponse


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite storage cleanly on application startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        description=(
            "AI-enabled manufacturing production disruption early warning "
            "and decision support platform."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        error_payload = ErrorResponse(
            error=f"http_{exc.status_code}",
            message=str(exc.detail),
            timestamp=datetime.now(timezone.utc),
            path=str(request.url.path),
        )
        return JSONResponse(status_code=exc.status_code, content=error_payload.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        error_payload = ErrorResponse(
            error="validation_error",
            message="Request payload or parameters failed schema validation.",
            details={"errors": exc.errors()},
            timestamp=datetime.now(timezone.utc),
            path=str(request.url.path),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=error_payload.model_dump(mode="json"),
        )

    @app.exception_handler(NotImplementedError)
    async def not_implemented_handler(
        request: Request, exc: NotImplementedError
    ) -> JSONResponse:
        error_payload = ErrorResponse(
            error="module_not_implemented",
            message=str(exc),
            details={"use_mock_data": settings.use_mock_data},
            timestamp=datetime.now(timezone.utc),
            path=str(request.url.path),
        )
        return JSONResponse(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            content=error_payload.model_dump(mode="json"),
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        error_payload = ErrorResponse(
            error="internal_server_error",
            message="An unexpected backend error occurred.",
            details={"exception_type": type(exc).__name__},
            timestamp=datetime.now(timezone.utc),
            path=str(request.url.path),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload.model_dump(mode="json"),
        )

    @app.get(f"{API_PREFIX}/health", response_model=HealthResponse, tags=["Health"])
    def health_check() -> HealthResponse:
        """Immediate liveness and configuration check endpoint."""
        current_settings = get_settings()
        db_path = init_db(current_settings.database_path)
        return HealthResponse(
            status="ok",
            service=APP_NAME,
            version=APP_VERSION,
            environment=current_settings.app_env,
            use_mock_data=current_settings.use_mock_data,
            nvidia_configured=current_settings.nvidia_configured,
            database_ready=db_path.exists(),
            timestamp=datetime.now(timezone.utc),
        )

    app.include_router(dashboard_router, prefix=API_PREFIX)
    app.include_router(machines_router, prefix=API_PREFIX)
    app.include_router(alerts_router, prefix=API_PREFIX)
    app.include_router(simulation_router, prefix=API_PREFIX)
    app.include_router(recommendations_router, prefix=API_PREFIX)

    return app


app = create_app()
