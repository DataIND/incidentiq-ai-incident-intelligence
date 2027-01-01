import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.constants import IncidentStatus, Severity
from app.core.permissions import Permission
from app.dependencies import PageParams, UoW, require
from app.models.user import User
from app.schemas.common import Page
from app.schemas.incident import (
    AssignRequest,
    CommentCreate,
    IncidentCreate,
    IncidentEventRead,
    IncidentRead,
    IncidentUpdate,
    StatusChange,
)
from app.services.incident_service import IncidentService

router = APIRouter(prefix="/incidents", tags=["incidents"])
Reader = Depends(require(Permission.INCIDENT_READ))
Writer = Annotated[User, Depends(require(Permission.INCIDENT_WRITE))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_incident(data: IncidentCreate, uow: UoW, actor: Writer) -> IncidentRead:
    return IncidentRead.model_validate(await IncidentService(uow).create(data, actor_id=actor.id))


@router.get("", dependencies=[Reader])
async def list_incidents(
    uow: UoW,
    page: PageParams,
    status: IncidentStatus | None = None,
    severity: Severity | None = None,
    service_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=300, description="Full-text search")] = None,
) -> Page[IncidentRead]:
    items, total = await IncidentService(uow).incidents.search(
        status=status,
        severity=severity,
        service_id=service_id,
        assignee_id=assignee_id,
        text=q,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[IncidentRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{incident_id}", dependencies=[Reader])
async def get_incident(incident_id: uuid.UUID, uow: UoW) -> IncidentRead:
    return IncidentRead.model_validate(await IncidentService(uow).get(incident_id))


@router.patch("/{incident_id}")
async def update_incident(
    incident_id: uuid.UUID, data: IncidentUpdate, uow: UoW, actor: Writer
) -> IncidentRead:
    incident = await IncidentService(uow).update(incident_id, data, actor_id=actor.id)
    return IncidentRead.model_validate(incident)


@router.post("/{incident_id}/status")
async def change_status(
    incident_id: uuid.UUID, data: StatusChange, uow: UoW, actor: Writer
) -> IncidentRead:
    incident = await IncidentService(uow).change_status(
        incident_id, data.status, actor_id=actor.id, comment=data.comment
    )
    return IncidentRead.model_validate(incident)


@router.put("/{incident_id}/assignee")
async def assign_incident(
    incident_id: uuid.UUID, data: AssignRequest, uow: UoW, actor: Writer
) -> IncidentRead:
    incident = await IncidentService(uow).assign(incident_id, data.assignee_id, actor_id=actor.id)
    return IncidentRead.model_validate(incident)


@router.post("/{incident_id}/comments", status_code=status.HTTP_201_CREATED)
async def add_comment(
    incident_id: uuid.UUID, data: CommentCreate, uow: UoW, actor: Writer
) -> IncidentEventRead:
    event = await IncidentService(uow).comment(incident_id, data.message, actor_id=actor.id)
    return IncidentEventRead.model_validate(event)


@router.get("/{incident_id}/timeline", dependencies=[Reader])
async def get_timeline(incident_id: uuid.UUID, uow: UoW) -> list[IncidentEventRead]:
    events = await IncidentService(uow).timeline(incident_id)
    return [IncidentEventRead.model_validate(event) for event in events]
