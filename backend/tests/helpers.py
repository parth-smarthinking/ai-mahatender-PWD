"""Small builders shared by the API tests."""

from pathlib import Path

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Department, User, UserRole
from app.modules.identity.security import hash_password

PASSWORD = "correct-horse-battery"
SAMPLE_TENDER = Path(__file__).resolve().parents[2] / "samples/synthetic/PWDE-2026-001"
NIT_PDF = SAMPLE_TENDER / "tender/nit.pdf"  # typed PDF: has real text
SCANNED_LICENCE = (  # B1's licence was generated as a scan: an image inside a PDF
    SAMPLE_TENDER / "bidders/B1_suryaprakash/01_electrical_contractor_licence.pdf"
)


async def make_department(session: AsyncSession, code: str) -> Department:
    department = Department(code=code, name=f"Department {code}")
    session.add(department)
    await session.flush()
    return department


async def make_user(
    session: AsyncSession,
    email: str,
    role: UserRole,
    department: Department | None = None,
) -> User:
    user = User(
        email=email,
        full_name="Test User",
        role=role,
        password_hash=hash_password(PASSWORD),
        department_id=department.id if department else None,
    )
    session.add(user)
    await session.flush()
    return user


async def auth(api: httpx.AsyncClient, email: str) -> dict[str, str]:
    response = await api.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


TENDER_BODY = {
    "reference_no": "PWDE-2026-001",
    "title": "Electrification of district hospital",
    "estimated_cost": "13454500.00",
    "emd_amount": "134600.00",
    "completion_months": 12,
}
