"""Catalog of services, environments and their dependencies."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select

from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.infrastructure.unit_of_work import UnitOfWork
from app.models.environment import Environment
from app.models.service import Service
from app.repositories.service_repository import EnvironmentRepository, ServiceRepository
from app.schemas.service import EnvironmentCreate, ServiceCreate, ServiceUpdate


class ServiceRegistry:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow
        self.services = ServiceRepository(uow.session)
        self.environments = EnvironmentRepository(uow.session)

    async def create_environment(
        self, data: EnvironmentCreate, *, actor_id: uuid.UUID | None
    ) -> Environment:
        if await self.environments.get_by_name(data.name):
            raise ConflictError("An environment with this name already exists")
        environment = self.environments.add(Environment(**data.model_dump()))
        await self.uow.session.flush()
        self.uow.audit("environment.created", "environment", environment.id, actor_id=actor_id)
        await self.uow.commit()
        return environment

    async def list_environments(self) -> Sequence[Environment]:
        query = select(Environment).order_by(Environment.name)
        return (await self.uow.session.scalars(query)).all()

    async def create(self, data: ServiceCreate, *, actor_id: uuid.UUID | None) -> Service:
        if await self.services.get_by_name(data.name):
            raise ConflictError("A service with this name already exists")
        service = self.services.add(Service(**data.model_dump(mode="json")))
        await self.uow.session.flush()
        self.uow.audit("service.created", "service", service.id, actor_id=actor_id)
        await self.uow.commit()
        return service

    async def get(self, service_id: uuid.UUID) -> Service:
        service = await self.services.get(service_id)
        if service is None:
            raise NotFoundError("Service not found")
        return service

    async def search(self, *, limit: int, offset: int) -> tuple[Sequence[Service], int]:
        query = select(Service).order_by(Service.name)
        return await self.services.paginate(query, limit=limit, offset=offset)

    async def update(
        self, service_id: uuid.UUID, data: ServiceUpdate, *, actor_id: uuid.UUID
    ) -> Service:
        service = await self.get(service_id)
        changes = data.model_dump(mode="json", exclude_unset=True)
        for required in ("description", "tier", "is_active"):
            if required in changes and changes[required] is None:
                raise ValidationFailedError(f"'{required}' cannot be null")
        for name, value in changes.items():
            setattr(service, name, value)
        self.uow.audit("service.updated", "service", service.id, actor_id=actor_id, **changes)
        await self.uow.commit()
        return service

    async def set_dependencies(
        self, service_id: uuid.UUID, names: list[str], *, actor_id: uuid.UUID | None
    ) -> Service:
        service = await self.get(service_id)
        found = await self.services.get_by_names(names)
        if unknown := sorted(set(names) - set(found)):
            raise ValidationFailedError(f"Unknown services: {', '.join(unknown)}")
        if service.name in found:
            raise ValidationFailedError("A service cannot depend on itself")
        await self.services.replace_dependencies(service.id, [s.id for s in found.values()])
        self.uow.audit(
            "service.dependencies_changed",
            "service",
            service.id,
            actor_id=actor_id,
            depends_on=sorted(found),
        )
        await self.uow.commit()
        return service

    async def resolve(
        self, service: str | None, environment: str | None
    ) -> tuple[Service | None, Environment | None]:
        """Turn the names used in requests into records."""
        found_service = found_environment = None
        if service:
            found_service = await self.services.get_by_name(service)
            if found_service is None:
                raise ValidationFailedError(f"Unknown service '{service}'")
        if environment:
            found_environment = await self.environments.get_by_name(environment)
            if found_environment is None:
                raise ValidationFailedError(f"Unknown environment '{environment}'")
        return found_service, found_environment
