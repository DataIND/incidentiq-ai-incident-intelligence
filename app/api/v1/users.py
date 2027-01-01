import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.permissions import Permission
from app.dependencies import PageParams, UoW, require
from app.models.user import User
from app.schemas.common import Page
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])
Manager = Annotated[User, Depends(require(Permission.USER_MANAGE))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(data: UserCreate, uow: UoW, actor: Manager) -> UserRead:
    return UserRead.model_validate(await UserService(uow).create(data, actor_id=actor.id))


@router.get("")
async def list_users(uow: UoW, _: Manager, page: PageParams) -> Page[UserRead]:
    items, total = await UserService(uow).list(limit=page.limit, offset=page.offset)
    return Page(
        items=[UserRead.model_validate(user) for user in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{user_id}")
async def get_user(user_id: uuid.UUID, uow: UoW, _: Manager) -> UserRead:
    return UserRead.model_validate(await UserService(uow).get(user_id))


@router.patch("/{user_id}")
async def update_user(user_id: uuid.UUID, data: UserUpdate, uow: UoW, actor: Manager) -> UserRead:
    return UserRead.model_validate(await UserService(uow).update(user_id, data, actor_id=actor.id))
