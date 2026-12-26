"""Send a shortfall email to the bidder (no AI). The result lands on the shortfall row:
email_status 'sent' with sent_at, or 'failed' with the mail server's reason (the officer can
press Resend). A refused email is a result, not a crash, so the job itself succeeds."""

import asyncio
import smtplib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.mail.smtp import MailNotConfigured, send
from app.models import Bid, BidShortfall, EmailStatus, Job
from app.modules.jobs.context import JobContext
from app.modules.shortfalls.email import build_message
from app.modules.shortfalls.items import letter_for


async def send_shortfall_email(ctx: JobContext) -> dict[str, Any]:
    shortfall = await ctx.session.get(
        BidShortfall, uuid.UUID(ctx.job.payload["shortfall_id"]), with_for_update=True
    )
    if shortfall is None:
        return {"skipped": "shortfall no longer exists"}
    if shortfall.email_status is not EmailStatus.QUEUED or not shortfall.email:
        return {"skipped": f"email already {shortfall.email_status.value}"}
    bid = await ctx.session.get(Bid, shortfall.bid_id)
    assert bid is not None
    settings = get_settings()
    letter = await letter_for(ctx.session, bid, shortfall.missing, shortfall.reply_by)
    message = build_message(settings, shortfall.email, letter)
    try:
        await asyncio.to_thread(send, settings, message)
    except (MailNotConfigured, smtplib.SMTPException, OSError) as exc:
        shortfall.email_status = EmailStatus.FAILED
        shortfall.email_error = (str(exc) or type(exc).__name__)[:1000]
        return {"sent": False, "error": shortfall.email_error}
    shortfall.email_status = EmailStatus.SENT
    shortfall.email_error = None
    shortfall.sent_at = datetime.now(UTC)
    return {"sent": True, "to": shortfall.email}


async def shortfall_email_failed(session: AsyncSession, job: Job, exc: Exception | None) -> None:
    """The officer sees why, and can press Resend. The runner commits."""
    shortfall = await session.get(BidShortfall, uuid.UUID(job.payload["shortfall_id"]))
    if shortfall is not None and shortfall.email_status is EmailStatus.QUEUED:
        shortfall.email_status = EmailStatus.FAILED
        shortfall.email_error = (job.error or "")[:1000]
