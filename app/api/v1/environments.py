from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.permissions import Permission
from app.dependencies import UoW, require
from app.models.user import User
from app.schemas.service import EnvironmentCreate, EnvironmentRead
from app.services.service_registry import ServiceRegistry

router = APIRouter(prefix="/environments", tags=["services"])


@router.get("", dependencies=[Depends(require(Permission.SERVICE_READ))])
async def list_environments(uow: UoW) -> list[EnvironmentRead]:
    rows = await ServiceRegistry(uow).list_environments()
    return [EnvironmentRead.model_validate(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_environment(
    data: EnvironmentCreate,
    uow: UoW,
    actor: Annotated[User, Depends(require(Permission.SERVICE_WRITE))],
) -> EnvironmentRead:
    row = await ServiceRegistry(uow).create_environment(data, actor_id=actor.id)
    return EnvironmentRead.model_validate(row)
