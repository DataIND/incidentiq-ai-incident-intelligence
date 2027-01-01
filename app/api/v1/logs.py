import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, UploadFile, status

from app.core.constants import LogLevel, TaskName
from app.core.exceptions import ServiceUnavailableError
from app.core.permissions import Permission
from app.dependencies import ContainerDep, PageParams, UoW, require
from app.schemas.common import Page
from app.schemas.log import IngestResult, LogBatch, LogPattern, LogRead, UploadAccepted
from app.services.log_service import LogService

router = APIRouter(prefix="/logs", tags=["logs"])
Reader = Depends(require(Permission.LOG_READ))
Writer = Depends(require(Permission.LOG_WRITE))


def get_service(uow: UoW, container: ContainerDep) -> LogService:
    return LogService(uow, container.settings)


Service = Annotated[LogService, Depends(get_service)]


@router.post("/batch", dependencies=[Writer])
async def ingest_batch(data: LogBatch, service: Service) -> IngestResult:
    """Stores valid entries and lists the rejected ones. Safe to retry."""
    return await service.ingest(data.entries)


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED, dependencies=[Writer])
async def upload_logs(
    file: UploadFile,
    container: ContainerDep,
    logs: Service,
    service: Annotated[str, Form()],
    environment: Annotated[str | None, Form()] = None,
) -> UploadAccepted:
    """Queues a JSON-lines or plain-text log file for background ingestion."""
    data = await file.read()
    key = await logs.store_upload(
        data, service=service, environment=environment, storage=container.storage
    )
    # A log file has no database row to recover from, so the client must retry.
    if not await container.publisher.publish(
        TaskName.INGEST_LOG_FILE, key, service, environment or ""
    ):
        await container.storage.delete(key)
        raise ServiceUnavailableError("The log file could not be queued; try again")
    return UploadAccepted(size_bytes=len(data))


@router.get("", dependencies=[Reader])
async def search_logs(
    logs: Service,
    page: PageParams,
    service_id: uuid.UUID | None = None,
    environment_id: uuid.UUID | None = None,
    level: LogLevel | None = None,
    trace_id: Annotated[str | None, Query(max_length=64)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    q: Annotated[str | None, Query(max_length=300)] = None,
) -> Page[LogRead]:
    items, total = await logs.logs.search(
        service_id=service_id,
        environment_id=environment_id,
        level=level,
        text=q,
        trace_id=trace_id,
        since=since,
        until=until,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[LogRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/patterns", dependencies=[Reader])
async def log_patterns(
    logs: Service,
    service_id: uuid.UUID | None = None,
    environment_id: uuid.UUID | None = None,
    minutes: Annotated[int, Query(ge=1, le=10_080)] = 60,
) -> list[LogPattern]:
    """Most frequent warning and error messages, grouped by template."""
    return await logs.patterns(
        service_id=service_id, environment_id=environment_id, minutes=minutes
    )
