"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.adapters.storage.sqlite import SqliteStore
from app.api.v1 import asr, catalog, health, reports, transcriptions
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.services.asr_engines import AsrEngineManager, build_engine_manager
from app.services.reports import ReportService, load_builtin_templates, load_rules
from app.services.seed import seed_demo


def create_app(
    settings: Settings | None = None,
    store: SqliteStore | None = None,
    engines: AsrEngineManager | None = None,
) -> FastAPI:
    """Build the FastAPI application with routers, error handling and the static UI."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = store or SqliteStore(settings.db_path)
        rules = load_rules(settings.department_rules)
        service = ReportService(db, rules, load_builtin_templates(settings.templates_dir))
        if settings.seed_demo:
            seed_demo(db, service)
        manager = engines or build_engine_manager(settings)
        app.state.store, app.state.rules, app.state.reports = db, rules, service
        app.state.engines = manager
        if settings.asr_preload:
            manager.preload_in_background()
        yield
        await manager.shutdown()
        if store is None:
            db.close()

    app = FastAPI(title="Voice2TI-RADS API", version=settings.app_version, lifespan=lifespan)

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "error": {"code": exc.code, "message": exc.message, "details": exc.details},
                "request_id": request.headers.get("X-Request-ID"),
            },
        )

    for module in (health, transcriptions, reports, catalog, asr):
        app.include_router(module.router, prefix="/api/v1")
    ui_dir = Path(settings.ui_dir)
    if ui_dir.is_dir():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app


app = create_app()
