"""Connects new alerts to incidents."""

from datetime import UTC, datetime, timedelta

from app.core.constants import SEVERITY_RANK, IncidentEventType, Severity
from app.models.alert import Alert
from app.models.incident import Incident
from app.services.incident_service import IncidentService

_OPENS_INCIDENT = SEVERITY_RANK[Severity.HIGH]


class AlertGrouper:
    """Alerts for one service and environment within the window share an incident.

    Only high and critical alerts open a new incident. Lower ones are stored, and
    still join an incident that is already active, where they are useful evidence.
    """

    def __init__(self, incidents: IncidentService, *, window_minutes: int) -> None:
        self.incidents = incidents
        self.window = timedelta(minutes=window_minutes)

    async def attach(self, alert: Alert) -> tuple[Incident | None, bool]:
        """Return the alert's incident, and whether it was opened just now."""
        if alert.service_id is None:
            return None, False
        incident = await self.incidents.incidents.find_groupable(
            service_id=alert.service_id,
            environment_id=alert.environment_id,
            since=datetime.now(UTC) - self.window,
        )
        opened = False
        if incident is None:
            if SEVERITY_RANK[alert.severity] < _OPENS_INCIDENT:
                return None, False
            incident = Incident(
                title=alert.title,
                description=alert.description,
                severity=alert.severity,
                service_id=alert.service_id,
                environment_id=alert.environment_id,
                detected_at=alert.starts_at,
            )
            await self.incidents.register(incident, actor_id=None)
            opened = True
        elif SEVERITY_RANK[alert.severity] > SEVERITY_RANK[incident.severity]:
            incident.severity = alert.severity
        # Keeps the grouping window open while alerts keep arriving.
        incident.updated_at = datetime.now(UTC)
        alert.incident_id = incident.id
        self.incidents.record_event(
            incident,
            IncidentEventType.ALERT_LINKED,
            f"Alert linked: {alert.title}",
            data={"alert_id": str(alert.id), "severity": alert.severity.value},
        )
        return incident, opened
