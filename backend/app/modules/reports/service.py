"""Making the technical evaluation report. Made fresh every time, never stored, audited."""

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid
from app.infrastructure.pdf.fonts import NotPrintable
from app.models import User
from app.modules.reports.schemas import ReportCreate
from app.modules.reports.technical import ReportData, Signatory, report_bids
from app.modules.reports.technical_pdf import generated_now, render
from app.services.access import get_tender_for
from app.services.audit import record_audit


async def make_report(
    tender_id: uuid.UUID, body: ReportCreate, session: AsyncSession, user: User
) -> tuple[bytes, str]:
    """The PDF and its file name; the name starts with DRAFT- until every result is final."""
    tender = await get_tender_for(session, user, tender_id)
    bids = await report_bids(session, tender)
    if not bids:
        raise Conflict("This tender has no bids to report")
    data = ReportData(
        reference_no=tender.reference_no,
        name_of_work=tender.title,
        office=body.office,
        estimated_cost=tender.estimated_cost,
        envelope_opened_on=body.envelope_opened_on,
        place=body.place,
        generated_at=generated_now(),
        bids=bids,
        signatories=[Signatory(s.role, s.name, s.designation) for s in body.signatories],
    )
    try:
        pdf, pages = await asyncio.to_thread(render, data)
    except NotPrintable:
        raise Invalid(
            "The tender, a bidder or the sign-off has letters that the PDF can't show. "
            "Write them in English or Marathi.",
        ) from None
    record_audit(
        session,
        action="report.generated",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={
            "final": data.final,
            "pages": pages,
            "results": {str(b.bid_id): b.result for b in bids},
        },
    )
    await session.commit()
    kind = "" if data.final else "DRAFT-"
    number = tender.reference_no.replace("/", "-")
    return pdf, f"{kind}Technical-Evaluation-Report-{number}.pdf"
