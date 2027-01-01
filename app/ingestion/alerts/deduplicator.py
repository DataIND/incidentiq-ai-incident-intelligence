"""Folds repeated notifications into one open alert."""

import hashlib
from datetime import UTC, datetime
from enum import StrEnum

from app.core.constants import SEVERITY_RANK, AlertStatus
from app.core.redaction import redact, redact_value
from app.models.alert import Alert
from app.models.environment import Environment
from app.models.service import Service
from app.repositories.alert_repository import AlertRepository
from app.schemas.alert import NormalizedAlert


class AlertOutcome(StrEnum):
    CREATED = "created"
    DEDUPLICATED = "deduplicated"
    RESOLVED = "resolved"
    IGNORED = "ignored"


def fingerprint(alert: NormalizedAlert) -> str:
    """Use the sender's identity for the alert, or derive one from its labels."""
    identity = alert.fingerprint or "\x1f".join(
        [
            alert.title,
            alert.service or "",
            alert.environment or "",
            *(f"{k}={v}" for k, v in sorted(alert.labels.items())),
        ]
    )
    return hashlib.sha256(identity.encode()).hexdigest()


class AlertDeduplicator:
    def __init__(self, alerts: AlertRepository) -> None:
        self.alerts = alerts

    async def apply(
        self,
        source: str,
        incoming: NormalizedAlert,
        *,
        service: Service | None,
        environment: Environment | None,
    ) -> tuple[Alert | None, AlertOutcome]:
        now = datetime.now(UTC)
        key = fingerprint(incoming)
        existing = await self.alerts.find_firing(source, key)
        if incoming.status is AlertStatus.RESOLVED:
            if existing is None:
                return None, AlertOutcome.IGNORED
            existing.status = AlertStatus.RESOLVED
            existing.ends_at = incoming.ends_at or now
            return existing, AlertOutcome.RESOLVED
        if existing is not None:
            existing.occurrences += 1
            existing.last_seen_at = now
            if SEVERITY_RANK[incoming.severity] > SEVERITY_RANK[existing.severity]:
                existing.severity = incoming.severity
            return existing, AlertOutcome.DEDUPLICATED
        alert = Alert(
            source=source,
            fingerprint=key,
            title=redact(incoming.title)[:300],
            description=redact(incoming.description),
            severity=incoming.severity,
            status=AlertStatus.FIRING,
            service_id=service.id if service else None,
            environment_id=environment.id if environment else None,
            labels=redact_value(incoming.labels),
            starts_at=incoming.starts_at or now,
            last_seen_at=now,
        )
        self.alerts.add(alert)
        return alert, AlertOutcome.CREATED
