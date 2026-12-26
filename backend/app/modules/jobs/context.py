"""What a job handler gets to work with.

One object instead of a growing list of parameters: adding something (say, a cache) later
means one new attribute here, not a change to every handler.
"""

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import LLMClient, bidder_ai_allowed
from app.infrastructure.storage.s3 import Storage
from app.models import Document, Job
from app.modules.jobs.service import new_job


@dataclass
class JobContext:
    session: AsyncSession
    storage: Storage
    job: Job
    llm: LLMClient | None = None  # None when AI is disabled
    follow_ups: list[uuid.UUID] = field(default_factory=list)
    # AI calls finish at the same time; a session does one thing at a time.
    _saving: asyncio.Lock = field(default_factory=asyncio.Lock)

    def llm_for(self, document: Document) -> LLMClient | None:
        """The AI for this file. A file from a bidder needs its own permission."""
        from_bidder = document.bid_id is not None or document.precheck_id is not None
        return None if from_bidder and not bidder_ai_allowed() else self.llm

    async def show(self, progress: int, live: dict[str, Any]) -> None:
        """How far the running job is, for the officer's screen
        (app/modules/evaluation/progress.py).
        The job's own result replaces it at the end."""
        async with self._saving:
            self.job.progress = min(progress, 99)
            self.job.result = live
            await self.session.commit()

    def start_after(self, kind: str, payload: dict[str, Any]) -> Job:
        """Create the next job. It is saved with this job's result and enqueued only after
        that commit, so it never starts if this job fails."""
        job = new_job(self.session, kind, payload)
        self.follow_ups.append(job.id)
        return job
