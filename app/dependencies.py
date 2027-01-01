"""FastAPI dependencies: unit of work, authentication, authorization, rate limits."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.container import Container
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.permissions import Permission
from app.core.security import decode_token
from app.infrastructure.unit_of_work import UnitOfWork
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_uow(container: ContainerDep) -> AsyncIterator[UnitOfWork]:
    async with container.unit_of_work() as uow:
        yield uow


UoW = Annotated[UnitOfWork, Depends(get_uow)]


async def get_current_user(
    container: ContainerDep,
    uow: UoW,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Authentication required")
    claims = decode_token(container.settings, credentials.credentials, kind="access")
    user = await uow.session.get(User, claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise AuthenticationError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission) -> Callable[..., Awaitable[User]]:
    """Dependency that returns the current user if their role grants ``permission``."""

    async def _check(user: CurrentUser) -> User:
        if permission not in user.role.permissions:
            raise PermissionDeniedError(f"Requires permission '{permission}'")
        return user

    return _check


def rate_limit(scope: str, limit_setting: str) -> Callable[..., Awaitable[None]]:
    """Per-user limit; ``limit_setting`` names the settings field holding the limit."""

    async def _check(container: ContainerDep, user: CurrentUser) -> None:
        limit = getattr(container.settings, limit_setting)
        await container.rate_limiter.check(scope, str(user.id), limit=limit)

    return _check


class Pagination:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    ) -> None:
        self.limit = limit
        self.offset = offset


PageParams = Annotated[Pagination, Depends()]
