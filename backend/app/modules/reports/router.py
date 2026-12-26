"""The technical evaluation report: a PDF made from the tender's results, for download.

POST /api/v1/tenders/{id}/evaluation/report    make the PDF now and return it

Made fresh on every request and not stored: the officer downloads it, signs it and uploads it
to the e-tender portal. No AI here and never a price. Each one made is audited (who, when, and
the results it showed).
"""

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response

from app.core.db import SessionDep
from app.models import User, UserRole
from app.modules.identity.dependencies import require_roles
from app.modules.reports import service
from app.modules.reports.schemas import ReportCreate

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
    pdf, name = await service.make_report(tender_id, body, session, user)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
