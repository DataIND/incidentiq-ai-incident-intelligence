"""Validate, redact, normalise and store log entries."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select

from app.core.redaction import redact, redact_value
from app.infrastructure.telemetry import LOGS_INGESTED
from app.infrastructure.unit_of_work import UnitOfWork
from app.ingestion.logs.normalizer import dedupe_key, message_template, normalise_level
from app.ingestion.logs.validators import MAX_MESSAGE_CHARS, rejection_reason
from app.models.environment import Environment
from app.models.service import Service
from app.repositories.log_repository import LogRepository
from app.schemas.log import IngestResult, LogEntryIn, RejectedEntry

_INSERT_CHUNK = 1000


class LogPipeline:
    def __init__(self, uow: UnitOfWork, *, retention_days: int) -> None:
        self.uow = uow
        self.logs = LogRepository(uow.session)
        self.retention_days = retention_days

    async def ingest(self, entries: Sequence[LogEntryIn]) -> IngestResult:
        """Store the valid entries and report the rest. Does not commit."""
        session = self.uow.session
        services = dict((await session.execute(select(Service.name, Service.id))).all())
        environments = dict((await session.execute(select(Environment.name, Environment.id))).all())
        rows: dict[str, dict[str, Any]] = {}
        rejected: list[RejectedEntry] = []
        for index, entry in enumerate(entries):
            reason = rejection_reason(
                entry.timestamp, entry.message, entry.attributes, retention_days=self.retention_days
            )
            if entry.service not in services:
                reason = f"unknown service '{entry.service}'"
            elif entry.environment and entry.environment not in environments:
                reason = f"unknown environment '{entry.environment}'"
            if reason:
                rejected.append(RejectedEntry(index=index, reason=reason))
                continue
            # PostgreSQL text cannot hold NUL. Redact before truncating, so that a
            # secret cut in half still matches its pattern.
            message = redact(entry.message.replace("\x00", ""))[:MAX_MESSAGE_CHARS]
            level = normalise_level(entry.level)
            service_id = services[entry.service]
            environment_id = environments[entry.environment] if entry.environment else None
            key = dedupe_key(
                service_id=service_id,
                environment_id=environment_id,
                event_id=entry.event_id,
                timestamp=entry.timestamp,
                level=level,
                message=message,
                trace_id=entry.trace_id,
            )
            rows[key] = {
                "timestamp": entry.timestamp,
                "service_id": service_id,
                "environment_id": environment_id,
                "level": level,
                "message": message,
                "template": message_template(message),
                "trace_id": entry.trace_id,
                "attributes": redact_value(entry.attributes),
                "dedupe_key": key,
            }
        values = list(rows.values())
        accepted = 0
        for start in range(0, len(values), _INSERT_CHUNK):
            accepted += await self.logs.insert_many(values[start : start + _INSERT_CHUNK])
        duplicates = len(entries) - len(rejected) - accepted
        LOGS_INGESTED.labels("accepted").inc(accepted)
        LOGS_INGESTED.labels("duplicate").inc(duplicates)
        LOGS_INGESTED.labels("rejected").inc(len(rejected))
        return IngestResult(accepted=accepted, duplicates=duplicates, rejected=rejected)
