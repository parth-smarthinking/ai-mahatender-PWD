"""Reusable FastAPI dependencies for "who is calling" and "are they allowed".

    @router.get("/something")
    async def handler(user: CurrentUser): ...                      # any logged-in user

    @router.post("/users", dependencies=[Depends(require_roles(UserRole.ADMIN))])
    async def create_user(...): ...                               # admins only

401 Unauthorized = we don't know who you are (no token, bad token, expired).
403 Forbidden    = we know who you are, but your role may not do this.
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import get_settings
from app.core.db import SessionDep
from app.models import User, UserRole
from app.modules.identity import sessions
from app.modules.identity.security import InvalidTokenError, decode_access_token

# Reads "Authorization: Bearer <token>" and wires the Authorize button in /docs to our login.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/login")

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    session: SessionDep, token: Annotated[str, Depends(oauth2_scheme)]
) -> User:
    try:
        user_id, sign_in_id = decode_access_token(token)
    except InvalidTokenError:
        raise _UNAUTHORIZED from None
    # Always reload from the database: a user deactivated a minute ago must lose access
    # now, not when their token expires. The role also comes from here, not the token.
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise _UNAUTHORIZED
    if sign_in_id and await sessions.is_revoked(session, sign_in_id):  # signed out
        raise _UNAUTHORIZED
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def sign_in_of(token: Annotated[str, Depends(oauth2_scheme)]) -> uuid.UUID | None:
    """The sign-in this request belongs to, for a key that must end together with it."""
    try:
        return decode_access_token(token)[1]
    except InvalidTokenError:
        raise _UNAUTHORIZED from None


SignInId = Annotated[uuid.UUID | None, Depends(sign_in_of)]


def require_roles(*roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """Builds a dependency that lets only the given roles through."""

    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role is not allowed to do this",
            )
        return user

    return check


Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
