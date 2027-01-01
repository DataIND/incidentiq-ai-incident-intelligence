"""Converts monitoring payloads into ``NormalizedAlert``."""

from collections.abc import Callable
from typing import Any

from pydantic import TypeAdapter, ValidationError

from app.core.constants import AlertStatus, Severity
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.schemas.alert import NormalizedAlert

MAX_ALERTS = 500

_SEVERITIES = {
    "critical": Severity.CRITICAL,
    "page": Severity.CRITICAL,
    "high": Severity.HIGH,
    "error": Severity.HIGH,
    "warning": Severity.MEDIUM,
    "medium": Severity.MEDIUM,
    "info": Severity.LOW,
    "low": Severity.LOW,
    "none": Severity.LOW,
}
_ALERT_LIST = TypeAdapter(list[NormalizedAlert])


def _alertmanager(payload: dict[str, Any]) -> list[NormalizedAlert]:
    """Prometheus Alertmanager webhooks, which Grafana also sends."""
    alerts = []
    for item in payload["alerts"]:
        labels = {str(k): str(v)[:500] for k, v in item.get("labels", {}).items()}
        annotations = item.get("annotations", {})
        resolved = item.get("status") == "resolved"
        name = labels.get("alertname", "Unnamed alert")
        alerts.append(
            NormalizedAlert(
                title=str(annotations.get("summary") or name)[:300],
                description=str(annotations.get("description", ""))[:10_000],
                severity=_SEVERITIES.get(labels.get("severity", "").lower(), Severity.MEDIUM),
                status=AlertStatus.RESOLVED if resolved else AlertStatus.FIRING,
                service=labels.get("service") or labels.get("job"),
                environment=labels.get("environment") or labels.get("env"),
                labels=labels,
                fingerprint=item.get("fingerprint"),
                starts_at=item.get("startsAt"),
                # Alertmanager sends year 1 or a future time while an alert is firing.
                ends_at=item.get("endsAt") if resolved else None,
            )
        )
    return alerts


def _generic(payload: dict[str, Any]) -> list[NormalizedAlert]:
    return _ALERT_LIST.validate_python(payload["alerts"])


_ADAPTERS: dict[str, Callable[[dict[str, Any]], list[NormalizedAlert]]] = {
    "alertmanager": _alertmanager,
    "grafana": _alertmanager,
    "generic": _generic,
}


def normalise_payload(source: str, payload: dict[str, Any]) -> list[NormalizedAlert]:
    adapter = _ADAPTERS.get(source)
    if adapter is None:
        raise NotFoundError(f"Unknown alert source; use one of: {', '.join(_ADAPTERS)}")
    items = payload.get("alerts")
    if not isinstance(items, list) or len(items) > MAX_ALERTS:
        raise ValidationFailedError(f"'alerts' must be a list of at most {MAX_ALERTS} items")
    try:
        return adapter(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        raise ValidationFailedError(f"Invalid alert at {location}: {first['msg']}") from exc
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValidationFailedError(f"The payload is not a valid {source} webhook") from exc
