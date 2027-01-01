import uuid
from collections import Counter
from typing import Any

from app.core.config import Settings
from app.infrastructure.telemetry import ALERTS_INGESTED
from app.infrastructure.unit_of_work import UnitOfWork
from app.ingestion.alerts.adapters import normalise_payload
from app.ingestion.alerts.deduplicator import AlertDeduplicator, AlertOutcome
from app.ingestion.alerts.grouper import AlertGrouper
from app.repositories.alert_repository import AlertRepository
from app.repositories.service_repository import EnvironmentRepository, ServiceRepository
from app.schemas.alert import AlertIngestResult
from app.services.incident_service import IncidentService


class AlertService:
    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self.uow = uow
        self.alerts = AlertRepository(uow.session)
        self.services = ServiceRepository(uow.session)
        self.environments = EnvironmentRepository(uow.session)
        self.deduplicator = AlertDeduplicator(self.alerts)
        self.grouper = AlertGrouper(
            IncidentService(uow), window_minutes=settings.alert_group_window_minutes
        )

    async def ingest(self, source: str, payload: dict[str, Any]) -> AlertIngestResult:
        incoming = normalise_payload(source, payload)
        await self.alerts.lock_ingestion()
        counts: Counter[AlertOutcome] = Counter()
        opened: list[uuid.UUID] = []
        for item in incoming:
            # An unknown service is not an error: losing an alert is worse than an
            # alert without a service.
            service = await self.services.get_by_name(item.service) if item.service else None
            environment = (
                await self.environments.get_by_name(item.environment) if item.environment else None
            )
            alert, outcome = await self.deduplicator.apply(
                source, item, service=service, environment=environment
            )
            counts[outcome] += 1
            if alert is not None and outcome is AlertOutcome.CREATED:
                await self.uow.session.flush()
                incident, is_new = await self.grouper.attach(alert)
                if incident and is_new:
                    opened.append(incident.id)
        await self.uow.commit()
        for outcome, count in counts.items():
            ALERTS_INGESTED.labels(source, outcome.value).inc(count)
        return AlertIngestResult(
            received=len(incoming),
            created=counts[AlertOutcome.CREATED],
            deduplicated=counts[AlertOutcome.DEDUPLICATED],
            resolved=counts[AlertOutcome.RESOLVED],
            incidents_opened=opened,
        )
