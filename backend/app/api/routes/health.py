"""Health endpoints.

/health        liveness: the app process is up (no dependency checks; cheap, for load balancers)
/health/ready  readiness: PostgreSQL, Redis and object storage all answer; 503 if any does not
"""

from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app import __version__
from app.core import health
from app.core.config import get_settings

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    app: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded"]
    components: dict[str, health.ComponentHealth]


@router.get("/health", response_model=LivenessResponse)
async def liveness() -> LivenessResponse:
    settings = get_settings()
    return LivenessResponse(
        status="ok", app=settings.app_name, version=__version__, environment=settings.environment
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse, "description": "A dependency is down"}},
)
async def readiness(response: Response) -> ReadinessResponse:
    components = await health.run_all_checks()
    all_ok = all(c.status == "ok" for c in components.values())
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ok" if all_ok else "degraded", components=components)
