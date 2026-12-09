"""FastAPI application factory."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.adapters.patients.local import LocalPatientDirectory
from app.adapters.slm.ollama import OllamaClient
from app.adapters.slm.openai_compat import OpenAICompatClient
from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.api.deps import require_user
from app.api.v1 import (
    asr,
    auth,
    catalog,
    consents,
    health,
    reports,
    transcriptions,
    voice_enrollment,
    voice_profiles,
)
from app.core.config import Settings, get_settings, legacy_prefix_values, legacy_slm_keys
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.forms import LUNGRADS_FORM_ID, enabled_form_ids, load_form_packs
from app.ontology import get_ontology
from app.ontology.prompt import ExtractionRequest, extraction_request
from app.services.asr_engines import (
    AsrEngineManager,
    DictationVad,
    build_dictation_vad,
    build_engine_manager,
)
from app.services.auth import AuthService
from app.services.dictation import VadConfig
from app.services.interfaces import SlmClient
from app.services.reports import ReportService, load_builtin_templates, load_rules
from app.services.seed import seed_demo
from app.services.slm import SlmRunner
from app.services.voice_profiles import VoiceProfileService

logger = logging.getLogger(__name__)


def build_slm(
    settings: Settings, service: ReportService, client: SlmClient | None = None
) -> SlmRunner | None:
    """SLM runner for the configured backend; None when the SLM is off."""
    legacy = legacy_slm_keys(os.environ)
    if legacy:
        logger.warning("Ignored %s: rename them to V2R_SLM_* in .env", ", ".join(legacy))
    renamed = legacy_prefix_values(os.environ)
    if renamed:
        logger.warning(
            "%d settings still use the old V2T_ prefix; rename them to V2R_ in .env",
            len(renamed),
        )
    if client is None:
        if settings.slm_backend == "ollama":
            client = OllamaClient(settings.slm_base_url, settings.slm_model, settings.slm_timeout_s)
        elif settings.slm_backend == "openai":
            if not settings.slm_api_key:
                raise ValueError("V2R_SLM_BACKEND=openai needs V2R_SLM_API_KEY")
            client = OpenAICompatClient(
                settings.slm_base_url,
                settings.slm_model,
                settings.slm_api_key,
                settings.slm_timeout_s,
                settings.slm_reasoning_effort,
            )
        else:
            return None
    request = extraction_request(get_ontology(), settings.prompt_extraction_version)
    logger.info("SLM %s, request %s", client.model, request.version)
    forms: dict[str, ExtractionRequest] = {}
    if service.lungrads is not None:  # V2R_FORMS lists lungrads-2022: same model, own request
        lung = service.lungrads.extraction_request(service.forms_root)
        forms[LUNGRADS_FORM_ID] = lung
        logger.info("SLM request %s for %s", lung.version, LUNGRADS_FORM_ID)
    return SlmRunner(
        client, request, service.store_slm_result, settings.slm_debounce_s, form_requests=forms
    )


def build_patient_directory(settings: Settings, store: SqlStore) -> LocalPatientDirectory:
    """Patient directory for the configured source (ADR 0008)."""
    if settings.patient_source != "local":
        raise ValueError(
            f"V2R_PATIENT_SOURCE={settings.patient_source!r} is not supported yet; use 'local'"
        )
    return LocalPatientDirectory(store, can_register=settings.patient_registration)


def create_app(
    settings: Settings | None = None,
    store: SqlStore | None = None,
    engines: AsrEngineManager | None = None,
    slm_client: SlmClient | None = None,
) -> FastAPI:
    """Build the FastAPI application with routers, error handling and the static UI."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = store or SqlStore.from_url(settings.database_url)
        if store is None:
            # the schema belongs to the migrations (`make migrate`), never created here
            migrations.check_up_to_date(db.engine)
        rules = load_rules(settings.department_rules)
        voices = VoiceProfileService(db)
        service = ReportService(
            db,
            rules,
            load_builtin_templates(settings.templates_dir),
            voices=voices,
            slm_sole_source=settings.slm_sole_source,
            forms=load_form_packs(settings.forms_dir, enabled_form_ids(settings)),
            # a draft pack (Lung-RADS 0.1-draft) is signed only outside hospital deployments:
            # local development (V2R_ENV=dev) and the online demo (owner decision 7)
            allow_draft_forms=settings.env == "dev" or settings.demo_mode,
        )
        if settings.seed_demo:
            seed_demo(db, service)
        frozen = service.freeze_legacy_finalized_templates()
        if frozen:
            logger.info("kept the current template for %d earlier finalized reports", frozen)
        frozen = service.freeze_legacy_finalized_extractions()
        if frozen:
            logger.info("kept the current extraction for %d earlier finalized reports", frozen)
        frozen = service.freeze_legacy_finalized_views()
        if frozen:
            logger.info("kept the current view for %d earlier finalized reports", frozen)
        manager = engines or build_engine_manager(settings)
        slm = build_slm(settings, service, slm_client)
        service.use_slm(slm)
        app.state.store, app.state.rules, app.state.reports = db, rules, service
        app.state.voices = voices
        app.state.patients = build_patient_directory(settings, db)
        app.state.auth = AuthService(db, settings)
        app.state.engines = manager
        # injected (fake) engines get the plain energy VAD: their test audio is tones
        app.state.vad = DictationVad(VadConfig()) if engines else build_dictation_vad(settings)
        if settings.asr_preload:
            manager.preload_in_background()
        yield
        await manager.shutdown()
        if slm is not None:
            await slm.aclose()
        if store is None:
            db.close()

    app = FastAPI(title="Voice2RADS API", version=settings.app_version, lifespan=lifespan)
    # the settings this app was built with; endpoints read them through deps.get_app_settings
    app.state.settings = settings

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "error": {"code": exc.code, "message": exc.message, "details": exc.details},
                "request_id": request.headers.get("X-Request-ID"),
            },
        )

    # asr guards its own routes: the dictation WebSocket answers in its message protocol
    for module in (health, auth, consents, asr):
        app.include_router(module.router, prefix="/api/v1")
    for module in (transcriptions, reports, catalog, voice_profiles, voice_enrollment):
        app.include_router(module.router, prefix="/api/v1", dependencies=[Depends(require_user)])
    ui_dir = Path(settings.ui_dir)
    if ui_dir.is_dir():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app


app = create_app()
