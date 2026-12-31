"""FastAPI application factory."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app import __version__
from app.core import health_router as health
from app.core.config import get_settings
from app.core.db import dispose_engine, get_session_factory
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import request_context_middleware
from app.infrastructure.queue.celery_queue import publish
from app.modules.bids import router as bids
from app.modules.checklists import router as criteria
from app.modules.clauses import router as clauses
from app.modules.dashboard import router as dashboard
from app.modules.documents import router as documents
from app.modules.documents import tender_router as tender_documents
from app.modules.drafting import office_router as office
from app.modules.drafting import router as tender_drafts
from app.modules.evaluation import router as evaluation
from app.modules.identity import auth_router as auth
from app.modules.identity import users_router as users
from app.modules.jobs import router as jobs
from app.modules.jobs.dispatch import dispatch_forever
from app.modules.prechecks import router as bidder
from app.modules.pricing import router as price
from app.modules.reports import router as reports
from app.modules.shortfalls import router as shortfall
from app.modules.signatures import router as signatures
from app.modules.tenders import router as tenders

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger.info("Starting %s v%s (%s)", settings.app_name, __version__, settings.environment)
    dispatcher = None
    if settings.job_dispatch_seconds > 0:
        dispatcher = asyncio.create_task(
            dispatch_forever(get_session_factory(), publish, settings.job_dispatch_seconds)
        )
    yield
    if dispatcher is not None:
        dispatcher.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await dispatcher
    await dispose_engine()
    logger.info("Stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="AI services for Mahatenders: PWD Electrical pilot.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(request_context_middleware)
    add_error_handlers(app)

    # Infra probes live at the root; feature APIs go under /api/v1 (added from step 3 on).
    app.include_router(health.router)
    api_v1 = APIRouter(prefix=settings.api_v1_prefix)
    api_v1.include_router(auth.router)
    api_v1.include_router(users.router)
    api_v1.include_router(tenders.router)
    api_v1.include_router(bids.router)
    api_v1.include_router(tender_documents.router)
    api_v1.include_router(documents.router)
    api_v1.include_router(jobs.router)
    api_v1.include_router(criteria.router)
    api_v1.include_router(evaluation.router)
    api_v1.include_router(shortfall.router)
    api_v1.include_router(signatures.router)
    api_v1.include_router(reports.router)
    api_v1.include_router(price.router)
    api_v1.include_router(bidder.router)
    api_v1.include_router(tender_drafts.router)
    api_v1.include_router(office.router)
    api_v1.include_router(clauses.router)
    api_v1.include_router(dashboard.router)
    app.include_router(api_v1)

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    return app


app = create_app()
