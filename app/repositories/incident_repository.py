import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select

from app.core.constants import ACTIVE_INCIDENT_STATUSES, IncidentStatus, Severity
from app.models.incident import Incident, IncidentEvent
from app.repositories.base import Repository


class IncidentRepository(Repository[Incident]):
    model = Incident

    async def search(
        self,
        *,
        status: IncidentStatus | None = None,
        severity: Severity | None = None,
        service_id: uuid.UUID | None = None,
        assignee_id: uuid.UUID | None = None,
        text: str | None = None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Incident], int]:
        query = select(Incident)
        if status:
            query = query.where(Incident.status == status)
        if severity:
            query = query.where(Incident.severity == severity)
        if service_id:
            query = query.where(Incident.service_id == service_id)
        if assignee_id:
            query = query.where(Incident.assignee_id == assignee_id)
        if text:
            query = query.where(
                Incident.search_vector.op("@@")(func.websearch_to_tsquery("english", text))
            )
        query = query.order_by(Incident.created_at.desc(), Incident.id)
        return await self.paginate(query, limit=limit, offset=offset)

    async def events(self, incident_id: uuid.UUID) -> Sequence[IncidentEvent]:
        query = (
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.id)
        )
        return (await self.session.scalars(query)).all()

    async def find_groupable(
        self, *, service_id: uuid.UUID, environment_id: uuid.UUID | None, since: datetime
    ) -> Incident | None:
        """Latest active incident that a new alert for this service should join."""
        query = (
            select(Incident)
            .where(
                Incident.service_id == service_id,
                Incident.environment_id.is_not_distinct_from(environment_id),
                Incident.status.in_(ACTIVE_INCIDENT_STATUSES),
                Incident.updated_at >= since,
            )
            .order_by(Incident.created_at.desc())
            .limit(1)
            .with_for_update()
        )
        return await self.session.scalar(query)
