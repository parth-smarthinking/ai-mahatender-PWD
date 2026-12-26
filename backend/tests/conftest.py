import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import asyncpg
import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_session
from app.infrastructure.ai.llm import LLMClient, get_bidder_llm, get_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.main import create_app

# Off by default (privacy); most tests need the fake AI to read bidder files.
os.environ["AI_BIDDER_DOCUMENTS"] = "true"

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def app() -> FastAPI:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# ---------------------------------------------------------------------------------------
# Database tests use a separate database, "<POSTGRES_DB>_test", on the same server.
# It is dropped and rebuilt with our Alembic migrations once per test run, so every run
# also proves the migrations work from an empty database.
# ---------------------------------------------------------------------------------------


async def _recreate_database(url: URL) -> None:
    admin_dsn = url.set(drivername="postgresql", database="postgres")
    try:
        conn = await asyncpg.connect(admin_dsn.render_as_string(hide_password=False))
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.fail(
            f"Can't reach PostgreSQL at {url.host}:{url.port} ({exc}). Run `make up` first.",
            pytrace=False,
        )
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    # A plain (sync) fixture: it runs once, before any test's event loop exists, so it can
    # start its own loops with asyncio.run (and so can Alembic's env.py).
    settings = get_settings()
    url = make_url(settings.database_url).set(database=f"{settings.postgres_db}_test")
    asyncio.run(_recreate_database(url))

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    # "%" is special in .ini values, so escape it in case a password contains one.
    rendered = url.render_as_string(hide_password=False)
    cfg.set_main_option("sqlalchemy.url", rendered.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return rendered


@pytest.fixture
async def db_session(test_database_url: str) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test, so tests can't see each other's
    data. Code under test may still call `commit()`: with join_transaction_mode=
    "create_savepoint" that only commits a savepoint inside our outer transaction."""
    engine = create_async_engine(test_database_url, poolclass=NullPool)
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


TEST_BUCKET = "mahatender-documents-test"


@pytest.fixture(scope="session")
def test_storage() -> Storage:
    """Real S3 storage (SeaweedFS from `make up`), but a separate bucket for tests."""
    storage = Storage(bucket=TEST_BUCKET)
    storage.ensure_bucket()
    return storage


class RecordingQueue:
    """Stands in for Celery in API tests: remembers which jobs were enqueued."""

    def __init__(self) -> None:
        self.job_ids: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.job_ids.append(job_id)


@pytest.fixture
def queue() -> RecordingQueue:
    return RecordingQueue()


class AIBox:
    """What the API's AI dependency returns in tests. None (= AI disabled) unless a test puts
    a FakeLLM in it. Never the real provider: tests must not spend money or change results."""

    def __init__(self) -> None:
        self.client: LLMClient | None = None


@pytest.fixture
def ai() -> AIBox:
    return AIBox()


@pytest.fixture
def session_factory(
    db_session: AsyncSession,
) -> Callable[[], AbstractAsyncContextManager[AsyncSession]]:
    """For code that opens its own sessions (the job runner): hands out the test session."""

    @asynccontextmanager
    async def _factory() -> AsyncIterator[AsyncSession]:
        yield db_session

    return _factory


@pytest.fixture
async def api(
    app: FastAPI,
    db_session: AsyncSession,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> AsyncIterator[httpx.AsyncClient]:
    """An API client whose requests use the test session, so everything a request writes
    is rolled back after the test, and the test can inspect it with `db_session`.
    Storage and the job queue are swapped the same way (dependency overrides)."""

    async def _test_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = _test_session
    app.dependency_overrides[get_storage] = lambda: test_storage
    app.dependency_overrides[get_job_queue] = lambda: queue
    app.dependency_overrides[get_llm] = lambda: ai.client
    app.dependency_overrides[get_bidder_llm] = lambda: ai.client
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
