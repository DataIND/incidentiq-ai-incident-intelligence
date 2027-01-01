import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import delete, select

from app.models.environment import Environment
from app.models.service import Service, ServiceDependency
from app.repositories.base import Repository


class ServiceRepository(Repository[Service]):
    model = Service

    async def get_by_name(self, name: str) -> Service | None:
        return await self.session.scalar(select(Service).where(Service.name == name))

    async def get_by_names(self, names: Iterable[str]) -> dict[str, Service]:
        rows = await self.session.scalars(select(Service).where(Service.name.in_(set(names))))
        return {service.name: service for service in rows}

    async def dependencies(self, service_id: uuid.UUID) -> Sequence[Service]:
        """Services that this one calls."""
        query = (
            select(Service)
            .join(ServiceDependency, ServiceDependency.depends_on_id == Service.id)
            .where(ServiceDependency.service_id == service_id)
            .order_by(Service.name)
        )
        return (await self.session.scalars(query)).all()

    async def dependents(self, service_id: uuid.UUID) -> Sequence[Service]:
        """Services that call this one."""
        query = (
            select(Service)
            .join(ServiceDependency, ServiceDependency.service_id == Service.id)
            .where(ServiceDependency.depends_on_id == service_id)
            .order_by(Service.name)
        )
        return (await self.session.scalars(query)).all()

    async def replace_dependencies(
        self, service_id: uuid.UUID, depends_on: Iterable[uuid.UUID]
    ) -> None:
        await self.session.execute(
            delete(ServiceDependency).where(ServiceDependency.service_id == service_id)
        )
        self.session.add_all(
            ServiceDependency(service_id=service_id, depends_on_id=other) for other in depends_on
        )


class EnvironmentRepository(Repository[Environment]):
    model = Environment

    async def get_by_name(self, name: str) -> Environment | None:
        return await self.session.scalar(select(Environment).where(Environment.name == name))
