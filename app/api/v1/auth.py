from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.dependencies import ContainerDep, CurrentUser, UoW
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RefreshRequest, TokenPair
from app.schemas.user import UserRead
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_service(uow: UoW, container: ContainerDep) -> AuthService:
    return AuthService(uow, container.settings)


Service = Annotated[AuthService, Depends(get_service)]


@router.post("/login")
async def login(
    data: LoginRequest, request: Request, container: ContainerDep, service: Service
) -> TokenPair:
    limit = container.settings.login_attempts_per_minute
    client = request.client.host if request.client else "unknown"
    # By address against password spraying, by account against distributed guessing.
    await container.rate_limiter.check("login-ip", client, limit=limit * 5)
    await container.rate_limiter.check("login-account", data.email.lower(), limit=limit)
    return await service.login(data.email, data.password.get_secret_value())


@router.post("/refresh")
async def refresh(data: RefreshRequest, service: Service) -> TokenPair:
    return await service.refresh(data.refresh_token.get_secret_value())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, service: Service) -> None:
    await service.logout(data.refresh_token.get_secret_value())


@router.get("/me")
async def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(data: ChangePasswordRequest, user: CurrentUser, service: Service) -> None:
    """Changes the password and signs out every session."""
    await service.change_password(
        user, data.current_password.get_secret_value(), data.new_password.get_secret_value()
    )
