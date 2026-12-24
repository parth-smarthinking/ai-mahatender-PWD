"""Shared building blocks for every table.

- `Base`: all models inherit from it, so SQLAlchemy (and Alembic) can find every table.
- `UUIDPrimaryKeyMixin`: a random UUID `id` instead of 1, 2, 3 (doesn't leak counts, can be
  generated anywhere).
- `TimestampMixin`: `created_at` / `updated_at`, stored in UTC with the time zone.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Predictable names for indexes and constraints (e.g. "fk_bids_tender_id_tenders").
# Without this, PostgreSQL invents names, and later migrations can't reliably drop them.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    # server_default: the database fills it in, so rows inserted by raw SQL get it too.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
