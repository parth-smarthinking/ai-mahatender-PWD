"""The database lock a job holds while it runs. It goes when its process goes."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def lock_key(job_id: uuid.UUID) -> int:
    """Postgres locks are named by a 64-bit number."""
    return int.from_bytes(job_id.bytes[:8], signed=True)


async def held_keys(session: AsyncSession) -> set[int]:
    """The keys locked now. Only looked at, never taken: a worker that wants one gets it."""
    rows = await session.scalars(
        text(
            "SELECT (classid::bigint << 32) | objid::bigint FROM pg_locks "
            "WHERE locktype = 'advisory' AND objsubid = 1 AND granted AND database = "
            "(SELECT oid FROM pg_database WHERE datname = current_database())"
        )
    )
    return set(rows)
