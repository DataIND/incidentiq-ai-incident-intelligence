import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header

from app.core.constants import AlertStatus, Severity
from app.core.exceptions import AuthenticationError
from app.core.permissions import Permission
from app.core.security import constant_time_equals
from app.dependencies import ContainerDep, PageParams, UoW, require
from app.repositories.alert_repository import AlertRepository
from app.schemas.alert import AlertIngestResult, AlertRead
from app.schemas.common import Page
from app.services.alert_service import AlertService

router = APIRouter(prefix="/alerts", tags=["alerts"])


async def verify_webhook_token(
    container: ContainerDep,
    x_webhook_token: Annotated[str | None, Header()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Accept the shared token as X-Webhook-Token or as a bearer token.

    Alertmanager can only send the second. With no token configured the endpoint
    stays closed instead of open.
    """
    expected = container.settings.alert_webhook_token.get_secret_value()
    supplied = x_webhook_token or (authorization or "").removeprefix("Bearer ")
    if not expected or not constant_time_equals(supplied, expected):
        raise AuthenticationError("Invalid webhook token")


@router.post("/webhooks/{source}", dependencies=[Depends(verify_webhook_token)])
async def receive_alerts(
    source: str, uow: UoW, container: ContainerDep, payload: Annotated[dict[str, Any], Body()]
) -> AlertIngestResult:
    """Receives alerts from ``alertmanager``, ``grafana`` or ``generic`` senders."""
    return await AlertService(uow, container.settings).ingest(source, payload)


@router.get("", dependencies=[Depends(require(Permission.ALERT_READ))])
async def list_alerts(
    uow: UoW,
    page: PageParams,
    status: AlertStatus | None = None,
    severity: Severity | None = None,
    service_id: uuid.UUID | None = None,
    incident_id: uuid.UUID | None = None,
) -> Page[AlertRead]:
    items, total = await AlertRepository(uow.session).search(
        status=status,
        severity=severity,
        service_id=service_id,
        incident_id=incident_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[AlertRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
