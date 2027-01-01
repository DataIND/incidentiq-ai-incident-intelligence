import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Identity, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import LogLevel
from app.models.base import Base, enum_type, fk, utcnow


class LogEntry(Base):
    __tablename__ = "log_entries"
    __table_args__ = (
        Index("ix_log_entries_service_id_timestamp", "service_id", "timestamp"),
        Index("ix_log_entries_timestamp_brin", "timestamp", postgresql_using="brin"),
        Index(
            "ix_log_entries_message_fts",
            text("to_tsvector('simple', message)"),
            postgresql_using="gin",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    timestamp: Mapped[datetime]
    service_id: Mapped[uuid.UUID] = fk("services.id", ondelete="CASCADE", index=False)
    environment_id: Mapped[uuid.UUID | None] = fk("environments.id", ondelete="SET NULL")
    level: Mapped[LogLevel] = mapped_column(enum_type(LogLevel))
    message: Mapped[str] = mapped_column(Text)
    # Message with ids and numbers masked, so repeated errors group together.
    template: Mapped[str] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(64), unique=True)
    ingested_at: Mapped[datetime] = mapped_column(default=utcnow)
