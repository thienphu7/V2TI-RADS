"""FastAPI application factory."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1 import health, reports, transcriptions
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    """Build the FastAPI application with routers and error handling."""
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="Voice2TI-RADS API", version=settings.app_version)

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "error": {"code": exc.code, "message": exc.message, "details": exc.details},
                "request_id": request.headers.get("X-Request-ID"),
            },
        )

    for module in (health, transcriptions, reports):
        app.include_router(module.router, prefix="/api/v1")
    return app


app = create_app()
