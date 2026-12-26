"""Starter data every environment needs: the pilot department and a first admin user.

Run with `make seed` (or `python -m app.seed`). Safe to run any number of times
("idempotent"): it looks rows up by their natural key and only adds what's missing.

Only reference data lives here. Sample tenders and bids come from samples/ in later steps.
"""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import dispose_engine, get_session_factory
from app.models import Department, User, UserRole
from app.modules.identity.security import hash_password

log = logging.getLogger(__name__)

PILOT_DEPARTMENT = {
    "code": "PWD_ELECTRICAL",
    "name": "Public Works Department - Electrical",
    "name_mr": "सार्वजनिक बांधकाम विभाग - विद्युत",
}
ADMIN_EMAIL = "admin@mahatender.local"


async def seed(session: AsyncSession, admin_password: str | None = None) -> dict[str, bool]:
    """Returns which rows were created (True) or already there (False).

    `admin_password` is set on the admin only if it has no password yet, so re-running the
    seed never overwrites a password someone changed since.
    """
    created: dict[str, bool] = {}

    department = await session.scalar(
        select(Department).where(Department.code == PILOT_DEPARTMENT["code"])
    )
    created["department"] = department is None
    if department is None:
        department = Department(**PILOT_DEPARTMENT)
        session.add(department)
        await session.flush()  # sends the INSERT now so department.id can be used below

    admin = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    created["admin"] = admin is None
    if admin is None:
        admin = User(
            email=ADMIN_EMAIL,
            full_name="System Administrator",
            role=UserRole.ADMIN,
            department_id=department.id,
        )
        session.add(admin)

    created["admin_password"] = admin.password_hash is None and admin_password is not None
    if created["admin_password"] and admin_password is not None:
        admin.password_hash = hash_password(admin_password)

    await session.commit()
    return created


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        secret = get_settings().seed_admin_password
        async with get_session_factory()() as session:
            created = await seed(session, secret.get_secret_value() if secret else None)
        for name, was_created in created.items():
            log.info("%-15s %s", name, "created" if was_created else "already present / skipped")
        if secret is None:
            log.info("SEED_ADMIN_PASSWORD is not set, so the admin has no password yet")
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
