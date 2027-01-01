import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select

from app.core.constants import AlertStatus, Severity
from app.models.alert import Alert
from app.repositories.base import Repository

_INGEST_LOCK = 727412


class AlertRepository(Repository[Alert]):
    model = Alert

    async def lock_ingestion(self) -> None:
        """Serialise webhooks until commit.

        Without this, two alerts arriving together could each open an incident for
        the same outage. Ingestion takes milliseconds, so one lock is enough.
        """
        await self.session.execute(select(func.pg_advisory_xact_lock(_INGEST_LOCK)))

    async def find_firing(self, source: str, fingerprint: str) -> Alert | None:
        query = select(Alert).where(
            Alert.source == source,
            Alert.fingerprint == fingerprint,
            Alert.status == AlertStatus.FIRING,
        )
        return await self.session.scalar(query)

    async def search(
        self,
        *,
        status: AlertStatus | None,
        severity: Severity | None,
        service_id: uuid.UUID | None,
        incident_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Alert], int]:
        query = select(Alert)
        if status:
            query = query.where(Alert.status == status)
        if severity:
            query = query.where(Alert.severity == severity)
        if service_id:
            query = query.where(Alert.service_id == service_id)
        if incident_id:
            query = query.where(Alert.incident_id == incident_id)
        query = query.order_by(Alert.last_seen_at.desc(), Alert.id)
        return await self.paginate(query, limit=limit, offset=offset)

    async def active_between(
        self,
        *,
        service_ids: Sequence[uuid.UUID],
        environment_id: uuid.UUID | None,
        since: datetime,
        until: datetime,
        limit: int = 20,
    ) -> Sequence[Alert]:
        """Alerts that were firing at any moment of the window, oldest first."""
        query = select(Alert).where(
            Alert.service_id.in_(service_ids),
            Alert.starts_at <= until,
            or_(Alert.ends_at.is_(None), Alert.ends_at >= since),
            or_(Alert.starts_at >= since, Alert.last_seen_at >= since),
        )
        if environment_id:
            query = query.where(Alert.environment_id == environment_id)
        return (await self.session.scalars(query.order_by(Alert.starts_at).limit(limit))).all()
