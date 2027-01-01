import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.permissions import Permission
from app.dependencies import PageParams, UoW, require
from app.models.user import User
from app.schemas.common import Page
from app.schemas.service import (
    DependenciesUpdate,
    ServiceCreate,
    ServiceDetail,
    ServiceRead,
    ServiceUpdate,
)
from app.services.service_registry import ServiceRegistry

router = APIRouter(prefix="/services", tags=["services"])
Reader = Depends(require(Permission.SERVICE_READ))
Writer = Annotated[User, Depends(require(Permission.SERVICE_WRITE))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_service(data: ServiceCreate, uow: UoW, actor: Writer) -> ServiceRead:
    return ServiceRead.model_validate(await ServiceRegistry(uow).create(data, actor_id=actor.id))


@router.get("", dependencies=[Reader])
async def list_services(uow: UoW, page: PageParams) -> Page[ServiceRead]:
    items, total = await ServiceRegistry(uow).search(limit=page.limit, offset=page.offset)
    return Page(
        items=[ServiceRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{service_id}", dependencies=[Reader])
async def get_service(service_id: uuid.UUID, uow: UoW) -> ServiceDetail:
    registry = ServiceRegistry(uow)
    service = await registry.get(service_id)
    return ServiceDetail(
        **ServiceRead.model_validate(service).model_dump(),
        depends_on=[s.name for s in await registry.services.dependencies(service.id)],
        used_by=[s.name for s in await registry.services.dependents(service.id)],
    )


@router.patch("/{service_id}")
async def update_service(
    service_id: uuid.UUID, data: ServiceUpdate, uow: UoW, actor: Writer
) -> ServiceRead:
    service = await ServiceRegistry(uow).update(service_id, data, actor_id=actor.id)
    return ServiceRead.model_validate(service)


@router.put("/{service_id}/dependencies")
async def set_dependencies(
    service_id: uuid.UUID, data: DependenciesUpdate, uow: UoW, actor: Writer
) -> ServiceDetail:
    await ServiceRegistry(uow).set_dependencies(service_id, data.depends_on, actor_id=actor.id)
    return await get_service(service_id, uow)
