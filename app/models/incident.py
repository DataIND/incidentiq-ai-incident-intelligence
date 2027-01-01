import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Computed, Identity, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import IncidentEventType, IncidentStatus, RootCauseCategory, Severity
from app.models.base import Base, TimestampMixin, UUIDMixin, enum_type, fk, utcnow


class Incident(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_status_created_at", "status", "created_at"),
        Index("ix_incidents_search_vector", "search_vector", postgresql_using="gin"),
    )

    number: Mapped[int] = mapped_column(Identity(), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[Severity] = mapped_column(enum_type(Severity), index=True)
    status: Mapped[IncidentStatus] = mapped_column(
        enum_type(IncidentStatus), default=IncidentStatus.OPEN
    )
    service_id: Mapped[uuid.UUID | None] = fk("services.id", ondelete="SET NULL")
    environment_id: Mapped[uuid.UUID | None] = fk("environments.id", ondelete="SET NULL")
    assignee_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    created_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=False)
    root_cause: Mapped[str | None] = mapped_column(Text)
    root_cause_category: Mapped[RootCauseCategory | None] = mapped_column(
        enum_type(RootCauseCategory)
    )
    resolution: Mapped[str | None] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(default=utcnow)
    acknowledged_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    # Optimistic lock: concurrent edits fail instead of overwriting each other.
    version: Mapped[int] = mapped_column(default=1)
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', title || ' ' || description || ' ' || "
            "coalesce(root_cause, '') || ' ' || coalesce(resolution, ''))",
            persisted=True,
        ),
        deferred=True,
    )

    __mapper_args__ = {"version_id_col": version}


class IncidentEvent(Base):
    """Timeline entry, including comments."""

    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    incident_id: Mapped[uuid.UUID] = fk("incidents.id", ondelete="CASCADE")
    type: Mapped[IncidentEventType] = mapped_column(enum_type(IncidentEventType))
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=False)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
