import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field

from app.core.constants import AlertStatus, Severity
from app.schemas.common import ORMModel


class NormalizedAlert(BaseModel):
    """What every monitoring tool's payload is converted to. Also the generic format."""

    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10_000)
    severity: Severity = Severity.MEDIUM
    status: AlertStatus = AlertStatus.FIRING
    service: str | None = Field(default=None, max_length=100)
    environment: str | None = Field(default=None, max_length=64)
    labels: dict[str, str] = Field(default={}, max_length=64)
    fingerprint: str | None = Field(default=None, max_length=200)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None


class AlertIngestResult(BaseModel):
    received: int
    created: int
    deduplicated: int
    resolved: int
    incidents_opened: list[uuid.UUID]


class AlertRead(ORMModel):
    id: uuid.UUID
    source: str
    title: str
    description: str
    severity: Severity
    status: AlertStatus
    service_id: uuid.UUID | None
    environment_id: uuid.UUID | None
    incident_id: uuid.UUID | None
    labels: dict[str, str]
    occurrences: int
    starts_at: datetime
    last_seen_at: datetime
    ends_at: datetime | None
