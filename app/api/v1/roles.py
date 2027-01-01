import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.permissions import Permission
from app.dependencies import UoW, require
from app.models.user import User
from app.schemas.user import RoleCreate, RoleRead, RoleUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/roles", tags=["roles"])
Manager = Annotated[User, Depends(require(Permission.USER_MANAGE))]


@router.get("")
async def list_roles(uow: UoW, _: Manager) -> list[RoleRead]:
    return [RoleRead.model_validate(role) for role in await UserService(uow).list_roles()]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_role(data: RoleCreate, uow: UoW, actor: Manager) -> RoleRead:
    return RoleRead.model_validate(await UserService(uow).create_role(data, actor_id=actor.id))


@router.patch("/{role_id}")
async def update_role(role_id: uuid.UUID, data: RoleUpdate, uow: UoW, actor: Manager) -> RoleRead:
    role = await UserService(uow).update_role(role_id, data, actor_id=actor.id)
    return RoleRead.model_validate(role)


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: uuid.UUID, uow: UoW, actor: Manager) -> None:
    await UserService(uow).delete_role(role_id, actor_id=actor.id)
