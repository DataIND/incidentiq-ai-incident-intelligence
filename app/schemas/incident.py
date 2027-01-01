import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import IncidentEventType, IncidentStatus, RootCauseCategory, Severity
from app.schemas.common import ORMModel


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(default="", max_length=20_000)
    severity: Severity
    service: str | None = Field(default=None, description="Service name")
    environment: str | None = Field(default=None, description="Environment name")
    detected_at: datetime | None = None


class IncidentUpdate(BaseModel):
    """``version`` is the one the client last read; a stale version is rejected."""

    version: int
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=20_000)
    severity: Severity | None = None
    root_cause: str | None = Field(default=None, max_length=20_000)
    root_cause_category: RootCauseCategory | None = None
    resolution: str | None = Field(default=None, max_length=20_000)


class StatusChange(BaseModel):
    status: IncidentStatus
    comment: str = Field(default="", max_length=5000)


class AssignRequest(BaseModel):
    assignee_id: uuid.UUID | None


class CommentCreate(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)


class IncidentRead(ORMModel):
    id: uuid.UUID
    number: int
    title: str
    description: str
    severity: Severity
    status: IncidentStatus
    service_id: uuid.UUID | None
    environment_id: uuid.UUID | None
    assignee_id: uuid.UUID | None
    root_cause: str | None
    root_cause_category: RootCauseCategory | None
    resolution: str | None
    detected_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    version: int


class IncidentEventRead(ORMModel):
    id: int
    type: IncidentEventType
    actor_id: uuid.UUID | None
    message: str
    data: dict[str, Any]
    created_at: datetime
