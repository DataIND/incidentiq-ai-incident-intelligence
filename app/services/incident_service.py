import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.core.constants import (
    INCIDENT_TRANSITIONS,
    IncidentEventType,
    IncidentStatus,
    TaskName,
)
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.infrastructure.unit_of_work import UnitOfWork
from app.models.incident import Incident, IncidentEvent
from app.models.user import User
from app.repositories.incident_repository import IncidentRepository
from app.schemas.incident import IncidentCreate, IncidentUpdate
from app.services.service_registry import ServiceRegistry

_NOT_NULLABLE = {"title", "description", "severity"}


class IncidentService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow
        self.incidents = IncidentRepository(uow.session)

    async def create(self, data: IncidentCreate, *, actor_id: uuid.UUID | None) -> Incident:
        service, environment = await ServiceRegistry(self.uow).resolve(
            data.service, data.environment
        )
        detected_at = data.detected_at or datetime.now(UTC)
        if detected_at.tzinfo is None:
            raise ValidationFailedError("detected_at must include a time zone")
        incident = Incident(
            title=data.title,
            description=data.description,
            severity=data.severity,
            service_id=service.id if service else None,
            environment_id=environment.id if environment else None,
            detected_at=detected_at,
            created_by_id=actor_id,
        )
        await self.register(incident, actor_id=actor_id)
        await self.uow.commit()
        return incident

    async def register(self, incident: Incident, *, actor_id: uuid.UUID | None) -> None:
        """Persist a new incident from any source, without committing."""
        self.incidents.add(incident)
        await self.uow.session.flush()
        self.record_event(
            incident,
            IncidentEventType.CREATED,
            f"Incident opened with severity {incident.severity.value}",
            actor_id=actor_id,
        )
        self.uow.audit("incident.created", "incident", incident.id, actor_id=actor_id)
        self.uow.enqueue(TaskName.INCIDENT_CREATED, str(incident.id))

    async def get(self, incident_id: uuid.UUID, *, for_update: bool = False) -> Incident:
        incident = await self.incidents.get(incident_id, for_update=for_update)
        if incident is None:
            raise NotFoundError("Incident not found")
        return incident

    async def update(
        self, incident_id: uuid.UUID, data: IncidentUpdate, *, actor_id: uuid.UUID
    ) -> Incident:
        incident = await self.get(incident_id, for_update=True)
        if incident.version != data.version:
            raise ConflictError("The incident was changed by someone else; reload it")
        changes = data.model_dump(exclude_unset=True, exclude={"version"})
        for name, value in changes.items():
            if value is None and name in _NOT_NULLABLE:
                raise ValidationFailedError(f"'{name}' cannot be null")
            setattr(incident, name, value)
        if changes:
            fields = ", ".join(sorted(changes))
            self.record_event(
                incident, IncidentEventType.UPDATED, f"Updated {fields}", actor_id=actor_id
            )
            self.uow.audit(
                "incident.updated", "incident", incident.id, actor_id=actor_id, fields=fields
            )
        await self.uow.commit()
        return incident

    async def change_status(
        self,
        incident_id: uuid.UUID,
        status: IncidentStatus,
        *,
        actor_id: uuid.UUID,
        comment: str = "",
    ) -> Incident:
        incident = await self.get(incident_id, for_update=True)
        self.apply_status(incident, status, actor_id=actor_id, comment=comment)
        self.uow.audit(
            "incident.status_changed",
            "incident",
            incident.id,
            actor_id=actor_id,
            status=status.value,
        )
        await self.uow.commit()
        return incident

    def apply_status(
        self,
        incident: Incident,
        status: IncidentStatus,
        *,
        actor_id: uuid.UUID | None,
        comment: str = "",
    ) -> None:
        previous = incident.status
        if status not in INCIDENT_TRANSITIONS[previous]:
            raise ConflictError(f"Cannot move an incident from '{previous}' to '{status}'")
        now = datetime.now(UTC)
        incident.status = status
        incident.acknowledged_at = incident.acknowledged_at or now
        if status is IncidentStatus.RESOLVED:
            incident.resolved_at = now
        elif status is IncidentStatus.CLOSED:
            incident.closed_at = now
        else:
            incident.resolved_at = None
        message = f"Status changed from {previous.value} to {status.value}"
        self.record_event(
            incident,
            IncidentEventType.STATUS_CHANGED,
            f"{message}: {comment}" if comment else message,
            actor_id=actor_id,
            data={"from": previous.value, "to": status.value},
        )

    async def assign(
        self, incident_id: uuid.UUID, assignee_id: uuid.UUID | None, *, actor_id: uuid.UUID
    ) -> Incident:
        incident = await self.get(incident_id, for_update=True)
        message = "Assignment removed"
        if assignee_id:
            assignee = await self.uow.session.get(User, assignee_id)
            if assignee is None or not assignee.is_active:
                raise ValidationFailedError("Unknown or inactive assignee")
            message = f"Assigned to {assignee.full_name}"
        incident.assignee_id = assignee_id
        self.record_event(incident, IncidentEventType.ASSIGNED, message, actor_id=actor_id)
        self.uow.audit(
            "incident.assigned",
            "incident",
            incident.id,
            actor_id=actor_id,
            assignee_id=str(assignee_id),
        )
        await self.uow.commit()
        return incident

    async def comment(
        self, incident_id: uuid.UUID, message: str, *, actor_id: uuid.UUID
    ) -> IncidentEvent:
        incident = await self.get(incident_id)
        event = self.record_event(incident, IncidentEventType.COMMENT, message, actor_id=actor_id)
        await self.uow.commit()
        return event

    async def timeline(self, incident_id: uuid.UUID) -> Sequence[IncidentEvent]:
        await self.get(incident_id)
        return await self.incidents.events(incident_id)

    def record_event(
        self,
        incident: Incident,
        type_: IncidentEventType,
        message: str,
        *,
        actor_id: uuid.UUID | None = None,
        data: dict[str, Any] | None = None,
    ) -> IncidentEvent:
        event = IncidentEvent(
            incident_id=incident.id, type=type_, message=message, actor_id=actor_id, data=data or {}
        )
        self.uow.session.add(event)
        return event
