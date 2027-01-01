import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert

from app.core.constants import LogLevel
from app.core.text_search import or_query
from app.models.log import LogEntry
from app.models.service import Service
from app.repositories.base import Repository

# Must match the expression of ix_log_entries_message_fts for the index to be used.
_MESSAGE_VECTOR: ColumnElement[Any] = literal_column("to_tsvector('simple', log_entries.message)")
_SEVERE = (LogLevel.WARNING, LogLevel.ERROR, LogLevel.CRITICAL)


class LogRepository(Repository[LogEntry]):
    model = LogEntry

    async def insert_many(self, rows: list[dict[str, Any]]) -> int:
        """Insert entries, skipping ones already stored. Returns how many were new."""
        if not rows:
            return 0
        query = (
            insert(LogEntry)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[LogEntry.dedupe_key])
            .returning(LogEntry.id)
        )
        return len((await self.session.scalars(query)).all())

    async def search(
        self,
        *,
        service_id: uuid.UUID | None,
        environment_id: uuid.UUID | None,
        level: LogLevel | None,
        text: str | None,
        trace_id: str | None,
        since: datetime | None,
        until: datetime | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[LogEntry], int]:
        query = select(LogEntry)
        if service_id:
            query = query.where(LogEntry.service_id == service_id)
        if environment_id:
            query = query.where(LogEntry.environment_id == environment_id)
        if level:
            query = query.where(LogEntry.level == level)
        if trace_id:
            query = query.where(LogEntry.trace_id == trace_id)
        if since:
            query = query.where(LogEntry.timestamp >= since)
        if until:
            query = query.where(LogEntry.timestamp <= until)
        if text:
            query = query.where(_MESSAGE_VECTOR.op("@@")(func.websearch_to_tsquery("simple", text)))
        query = query.order_by(LogEntry.timestamp.desc(), LogEntry.id.desc())
        return await self.paginate(query, limit=limit, offset=offset)

    async def patterns(
        self,
        *,
        service_ids: Sequence[uuid.UUID],
        environment_id: uuid.UUID | None,
        since: datetime,
        until: datetime,
        text: str | None = None,
        levels: Sequence[LogLevel] = _SEVERE,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Message templates with counts, which condense thousands of lines into a few.

        With ``text``, templates that match more of its words come first.
        """
        count = func.count()
        query = (
            select(
                Service.name.label("service"),
                LogEntry.level,
                LogEntry.template,
                func.min(LogEntry.message).label("sample"),
                count.label("count"),
                func.min(LogEntry.timestamp).label("first_seen"),
                func.max(LogEntry.timestamp).label("last_seen"),
            )
            .join(Service, Service.id == LogEntry.service_id)
            .where(
                LogEntry.service_id.in_(service_ids),
                LogEntry.timestamp.between(since, until),
                LogEntry.level.in_(levels),
            )
            .group_by(Service.name, LogEntry.level, LogEntry.template)
            .order_by(count.desc(), LogEntry.template)
            .limit(limit)
        )
        if environment_id:
            query = query.where(LogEntry.environment_id == environment_id)
        if text:
            ts_query = func.to_tsquery("simple", or_query(text))
            rank = func.max(func.ts_rank(_MESSAGE_VECTOR, ts_query))
            query = query.where(_MESSAGE_VECTOR.op("@@")(ts_query))
            query = query.order_by(None).order_by(rank.desc(), count.desc())
        return [dict(row) for row in (await self.session.execute(query)).mappings()]

    async def purge_before(self, cutoff: datetime, *, batch: int = 10_000) -> int:
        """Delete one batch of old entries; small batches keep locks short."""
        ids = select(LogEntry.id).where(LogEntry.timestamp < cutoff).limit(batch)
        result = await self.session.execute(delete(LogEntry).where(LogEntry.id.in_(ids)))
        return result.rowcount  # type: ignore[attr-defined]
