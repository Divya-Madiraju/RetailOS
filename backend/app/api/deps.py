"""FastAPI authentication and RBAC authorization dependencies."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.models.identity import User
from app.services.auth_service import serialize_user

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from a Bearer access token."""
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Authentication token is missing.")

    payload = decode_token(credentials.credentials, expected_type="access")
    if not payload or "sub" not in payload:
        raise UnauthorizedError("Invalid or expired authentication token.")

    user = (
        await db.execute(select(User).where(User.id == payload["sub"]))
    ).scalar_one_or_none()
    if not user or not user.is_active:
        raise UnauthorizedError("User account is unavailable or inactive.")
    return user


def require_permissions(*required_codes: str) -> Callable:
    """Dependency factory enforcing one or more RBAC permission codes."""

    async def dependency(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if current_user.is_superuser:
            return current_user
        user_read = await serialize_user(db, current_user)
        user_perms = set(user_read.permissions)
        missing = [code for code in required_codes if code not in user_perms]
        if missing:
            raise ForbiddenError(
                f"Missing required permissions: {', '.join(missing)}",
                details={"missing_permissions": missing},
            )
        return current_user

    return dependency
