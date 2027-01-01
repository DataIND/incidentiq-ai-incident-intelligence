"""Publishing background tasks to RabbitMQ through Celery."""

import asyncio
import logging
from typing import Protocol

from celery import Celery

from app.core.config import Settings
from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class TaskPublisher(Protocol):
    async def publish(self, task: str, *args: str) -> bool: ...


def create_celery(settings: Settings) -> Celery:
    celery = Celery("incidentiq", broker=settings.celery_broker_url)
    celery.conf.update(
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        task_ignore_result=True,
        # A task is redelivered if its worker dies; every task is idempotent.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        # Stay below RabbitMQ's 30 minute delivery acknowledgement timeout.
        task_soft_time_limit=25 * 60,
        task_time_limit=26 * 60,
        worker_max_tasks_per_child=200,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"confirm_publish": True},
        task_default_queue="default",
        task_routes={
            "documents.*": {"queue": "documents"},
            "logs.*": {"queue": "documents"},
            "investigations.*": {"queue": "agents"},
            "remediations.*": {"queue": "agents"},
        },
    )
    return celery


class CeleryTaskPublisher:
    def __init__(self, celery: Celery) -> None:
        self._celery = celery

    async def publish(self, task: str, *args: str) -> bool:
        """Publish a task and report whether the broker accepted it.

        An outage is logged, not raised: work that has a database row is already
        committed as pending, and ``maintenance.recover_stalled`` publishes it again.
        """
        try:
            await asyncio.to_thread(
                self._celery.send_task,
                task,
                args=args,
                headers={"request_id": request_id_var.get()},
                retry=True,
                retry_policy={"max_retries": 2, "interval_start": 0.2, "interval_max": 0.5},
            )
        except Exception:
            logger.exception("task_publish_failed", extra={"task": task})
            return False
        return True


async def check_broker(celery: Celery) -> None:
    def _connect() -> None:
        with celery.connection_for_write(connect_timeout=2) as connection:
            connection.ensure_connection(max_retries=0, timeout=2)

    await asyncio.to_thread(_connect)
