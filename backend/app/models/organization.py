"""Who is involved: departments, their users, and bidding companies."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import UserRole, str_enum

if TYPE_CHECKING:  # imported only for type hints, avoids circular imports at runtime
    from app.models.tender import Bid, Tender


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(40), unique=True)  # e.g. "PWD_ELECTRICAL"
    name: Mapped[str] = mapped_column(String(200))
    name_mr: Mapped[str | None] = mapped_column(String(200))  # Marathi name

    # lazy="raise": loading related rows must be asked for explicitly (selectinload).
    # Async SQLAlchemy can't load them silently on attribute access, so this turns a
    # confusing runtime error into a clear one.
    users: Mapped[list["User"]] = relationship(back_populates="department", lazy="raise")
    tenders: Mapped[list["Tender"]] = relationship(back_populates="department", lazy="raise")


class Company(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A bidding contractor firm."""

    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(300))
    pan: Mapped[str | None] = mapped_column(String(10), unique=True)
    gstin: Mapped[str | None] = mapped_column(String(15), unique=True)

    bids: Mapped[list["Bid"]] = relationship(back_populates="company", lazy="raise")
    users: Mapped[list["User"]] = relationship(back_populates="company", lazy="raise")


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"))
    password_hash: Mapped[str | None] = mapped_column(String(255))  # set in step 3 (auth)
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")

    # Officers belong to a department; bidders belong to a company.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), index=True
    )

    department: Mapped[Department | None] = relationship(back_populates="users", lazy="raise")
    company: Mapped[Company | None] = relationship(back_populates="users", lazy="raise")
