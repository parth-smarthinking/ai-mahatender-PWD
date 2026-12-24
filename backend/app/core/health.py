"""Dependency checks for the readiness endpoint: PostgreSQL, Redis and object storage."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Literal

import boto3
from botocore.config import Config as BotoConfig
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_engine


class ComponentHealth(BaseModel):
    status: Literal["ok", "error"]
    latency_ms: float
    detail: str | None = None


async def _timed(check: Callable[[], Awaitable[None]]) -> ComponentHealth:
    timeout = get_settings().health_check_timeout_seconds
    start = time.perf_counter()
    try:
        await asyncio.wait_for(check(), timeout=timeout)
    except TimeoutError:
        return ComponentHealth(
            status="error", latency_ms=round(timeout * 1000, 1), detail="timed out"
        )
    except Exception as exc:  # report any failure as unhealthy, never crash the probe
        return ComponentHealth(
            status="error",
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
            detail=f"{type(exc).__name__}: {exc}"[:300],
        )
    return ComponentHealth(status="ok", latency_ms=round((time.perf_counter() - start) * 1000, 1))


async def check_postgres() -> ComponentHealth:
    async def run() -> None:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))

    return await _timed(run)


async def check_redis() -> ComponentHealth:
    async def run() -> None:
        client = Redis.from_url(get_settings().redis_url)
        try:
            await client.ping()
        finally:
            await client.aclose()

    return await _timed(run)


def _head_bucket() -> None:
    s = get_settings()
    client = boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key.get_secret_value(),
        region_name=s.s3_region,
        config=BotoConfig(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
    )
    client.head_bucket(Bucket=s.s3_bucket)  # checks credentials AND that the bucket exists


async def check_storage() -> ComponentHealth:
    async def run() -> None:
        await asyncio.to_thread(_head_bucket)  # boto3 is blocking; keep it off the event loop

    return await _timed(run)


CHECKS: dict[str, Callable[[], Awaitable[ComponentHealth]]] = {
    "postgres": check_postgres,
    "redis": check_redis,
    "storage": check_storage,
}


async def run_all_checks() -> dict[str, ComponentHealth]:
    results = await asyncio.gather(*(check() for check in CHECKS.values()))
    return dict(zip(CHECKS.keys(), results, strict=True))
