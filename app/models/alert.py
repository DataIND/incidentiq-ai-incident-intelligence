import uuid
from datetime import datetime

from sqlalchemy import Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import AlertStatus, Severity
from app.models.base import Base, TimestampMixin, UUIDMixin, enum_type, fk


class Alert(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        # One open alert per fingerprint; repeats only raise ``occurrences``.
        Index(
            "uq_alerts_firing_fingerprint",
            "source",
            "fingerprint",
            unique=True,
            postgresql_where=text("status = 'firing'"),
        ),
        Index("ix_alerts_service_id_starts_at", "service_id", "starts_at"),
    )

    source: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[Severity] = mapped_column(enum_type(Severity))
    status: Mapped[AlertStatus] = mapped_column(enum_type(AlertStatus), index=True)
    service_id: Mapped[uuid.UUID | None] = fk("services.id", ondelete="SET NULL", index=False)
    environment_id: Mapped[uuid.UUID | None] = fk("environments.id", ondelete="SET NULL")
    incident_id: Mapped[uuid.UUID | None] = fk("incidents.id", ondelete="SET NULL")
    labels: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    occurrences: Mapped[int] = mapped_column(default=1)
    starts_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
