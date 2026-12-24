"""The technical evaluation report: a PDF made from the tender's results, for download.

POST /api/v1/tenders/{id}/evaluation/report    make the PDF now and return it

Made fresh on every request and not stored: the officer downloads it, signs it and uploads it
to the e-tender portal. No AI here and never a price. Each one made is audited (who, when, and
the results it showed).
"""

import asyncio
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import require_roles
from app.core.db import SessionDep
from app.models import User, UserRole
from app.reports.fonts import NotPrintable
from app.reports.technical import ReportData, Signatory, report_bids
from app.reports.technical_pdf import generated_now, render
from app.schemas.report import ReportCreate
from app.services.access import get_tender_for
from app.services.audit import record_audit

router = APIRouter(prefix="/tenders", tags=["evaluation report"])

Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]


@router.post(
    "/{tender_id}/evaluation/report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def make_report(
    tender_id: uuid.UUID, body: ReportCreate, session: SessionDep, user: Officer
) -> Response:
    tender = await get_tender_for(session, user, tender_id)
    bids = await report_bids(session, tender)
    if not bids:
        raise HTTPException(status.HTTP_409_CONFLICT, "This tender has no bids to report")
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
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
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
    filename = quote(
        f"{kind}Technical-Evaluation-Report-{tender.reference_no.replace('/', '-')}.pdf"
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
