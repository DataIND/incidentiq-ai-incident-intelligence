import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import Settings
from app.core.exceptions import PayloadTooLargeError, ValidationFailedError
from app.infrastructure.unit_of_work import UnitOfWork
from app.ingestion.logs.parser import ParsedLog, parse_log_text
from app.ingestion.logs.pipeline import LogPipeline
from app.integrations.storage.base import ObjectStorage
from app.models.service import Service
from app.repositories.log_repository import LogRepository
from app.schemas.log import IngestResult, LogEntryIn, LogPattern
from app.services.service_registry import ServiceRegistry

_FILE_BATCH = 5000


class LogService:
    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self.uow = uow
        self.settings = settings
        self.logs = LogRepository(uow.session)
        self.pipeline = LogPipeline(uow, retention_days=settings.log_retention_days)

    async def ingest(self, entries: list[LogEntryIn]) -> IngestResult:
        result = await self.pipeline.ingest(entries)
        await self.uow.commit()
        return result

    async def store_upload(
        self, data: bytes, *, service: str, environment: str | None, storage: ObjectStorage
    ) -> str:
        """Save a raw log file for the worker and return its storage key."""
        if len(data) > self.settings.max_upload_bytes:
            raise PayloadTooLargeError("The log file is too large")
        if not data.strip():
            raise ValidationFailedError("The log file is empty")
        await ServiceRegistry(self.uow).resolve(service, environment)
        key = f"log-uploads/{uuid.uuid4()}.log"
        await storage.put(key, data, content_type="text/plain")
        return key

    async def ingest_file(
        self, data: bytes, *, service: str, environment: str | None
    ) -> dict[str, int]:
        totals = {"accepted": 0, "duplicates": 0, "rejected": 0, "unparsed": 0}
        batch: list[LogEntryIn] = []

        async def flush() -> None:
            result = await self.ingest(batch)
            totals["accepted"] += result.accepted
            totals["duplicates"] += result.duplicates
            totals["rejected"] += len(result.rejected)
            batch.clear()

        for parsed in parse_log_text(data.decode("utf-8-sig", errors="replace")):
            if parsed is None:
                totals["unparsed"] += 1
                continue
            batch.append(_to_entry(parsed, service, environment))
            if len(batch) >= _FILE_BATCH:
                await flush()
        if batch:
            await flush()
        return totals

    async def patterns(
        self, *, service_id: uuid.UUID | None, environment_id: uuid.UUID | None, minutes: int
    ) -> list[LogPattern]:
        now = datetime.now(UTC)
        service_ids = (
            [service_id]
            if service_id
            else list((await self.uow.session.scalars(select(Service.id))).all())
        )
        rows = await self.logs.patterns(
            service_ids=service_ids,
            environment_id=environment_id,
            since=now - timedelta(minutes=minutes),
            until=now,
            limit=50,
        )
        return [LogPattern(**row) for row in rows]


def _to_entry(parsed: ParsedLog, service: str, environment: str | None) -> LogEntryIn:
    return LogEntryIn(
        timestamp=parsed.timestamp,
        service=service,
        environment=environment,
        level=parsed.level[:20],
        message=parsed.message[:100_000],
        trace_id=parsed.trace_id[:64] if parsed.trace_id else None,
        attributes=parsed.attributes,
    )
