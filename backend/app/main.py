"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app import __version__
from app.api.routes import (
    auth,
    bidder,
    criteria,
    documents,
    evaluation,
    health,
    price,
    reports,
    shortfall,
    signatures,
    tender_drafts,
    tenders,
    users,
)
from app.core.config import get_settings
from app.core.db import dispose_engine
from app.core.errors import add_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import request_context_middleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger.info("Starting %s v%s (%s)", settings.app_name, __version__, settings.environment)
    yield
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
    api_v1.include_router(documents.router)
    api_v1.include_router(criteria.router)
    api_v1.include_router(evaluation.router)
    api_v1.include_router(shortfall.router)
    api_v1.include_router(signatures.router)
    api_v1.include_router(reports.router)
    api_v1.include_router(price.router)
    api_v1.include_router(bidder.router)
    api_v1.include_router(tender_drafts.router)
    app.include_router(api_v1)

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    return app


app = create_app()
