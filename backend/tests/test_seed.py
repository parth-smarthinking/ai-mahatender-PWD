from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Department, User, UserRole
from app.modules.identity.security import verify_password
from app.seed import ADMIN_EMAIL, seed


async def test_seed_creates_pilot_department_and_admin(db_session: AsyncSession) -> None:
    created = await seed(db_session, admin_password="first-password-123")
    assert created == {"department": True, "admin": True, "admin_password": True}

    admin = await db_session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert admin is not None
    assert admin.role is UserRole.ADMIN
    assert verify_password("first-password-123", admin.password_hash)


async def test_seed_is_safe_to_run_twice(db_session: AsyncSession) -> None:
    await seed(db_session, admin_password="first-password-123")
    created = await seed(db_session, admin_password="other-password-456")
    assert created == {"department": False, "admin": False, "admin_password": False}
    assert await db_session.scalar(select(func.count()).select_from(Department)) == 1

    # the second run must not overwrite the password
    admin = await db_session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert admin is not None
    assert verify_password("first-password-123", admin.password_hash)
