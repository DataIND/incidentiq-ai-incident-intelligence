import uuid
from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel, Field

from app.core.constants import LogLevel
from app.schemas.common import ORMModel


class LogEntryIn(BaseModel):
    timestamp: AwareDatetime
    service: str = Field(max_length=100)
    environment: str | None = Field(default=None, max_length=64)
    level: str = Field(default="info", max_length=20)
    message: str = Field(min_length=1, max_length=100_000)
    trace_id: str | None = Field(default=None, max_length=64)
    attributes: dict[str, Any] = {}
    event_id: str | None = Field(default=None, max_length=200)


class LogBatch(BaseModel):
    entries: list[LogEntryIn] = Field(min_length=1, max_length=1000)


class RejectedEntry(BaseModel):
    index: int
    reason: str


class IngestResult(BaseModel):
    accepted: int
    duplicates: int
    rejected: list[RejectedEntry]


class UploadAccepted(BaseModel):
    status: str = "queued"
    size_bytes: int


class LogRead(ORMModel):
    id: int
    timestamp: datetime
    service_id: uuid.UUID
    environment_id: uuid.UUID | None
    level: LogLevel
    message: str
    trace_id: str | None
    attributes: dict[str, Any]


class LogPattern(BaseModel):
    service: str
    level: LogLevel
    template: str
    sample: str
    count: int
    first_seen: datetime
    last_seen: datetime
