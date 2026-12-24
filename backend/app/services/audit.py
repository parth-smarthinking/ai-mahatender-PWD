"""Writing to the audit log.

Call `record_audit(...)` in the same session (and so the same transaction) as the change it
describes: either both are saved or neither is. An audit entry for a change that was rolled
back, or a change with no audit entry, would both be wrong.
"""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_var
from app.models import AuditLog, User


def record_audit(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    actor: User | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor.id if actor else None,
        before=before,
        after=after,
        # links this entry to the API log lines ("-" means not inside a request, e.g. a script)
        request_id=None if (rid := request_id_var.get()) == "-" else rid,
    )
    session.add(entry)
    return entry
