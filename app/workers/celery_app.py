"""Celery application: ``celery -A app.workers.celery_app worker``."""

import os
from typing import Any

from celery.signals import (
    setup_logging,
    task_postrun,
    task_prerun,
    worker_process_init,
    worker_ready,
)
from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.multiprocess import MultiProcessCollector

from app.core.config import get_settings
from app.core.constants import TaskName
from app.core.logging import configure_logging, request_id_var
from app.infrastructure.rabbitmq import create_celery

settings = get_settings()
celery_app = create_celery(settings)
celery_app.conf.include = [
    "app.workers.alert_tasks",
    "app.workers.document_tasks",
    "app.workers.log_tasks",
    "app.workers.investigation_tasks",
    "app.workers.maintenance_tasks",
]
celery_app.conf.beat_schedule = {
    "recover-stalled-work": {"task": TaskName.RECOVER_STALLED.value, "schedule": 60.0},
    "purge-expired-data": {"task": TaskName.PURGE_EXPIRED.value, "schedule": 3600.0},
}


@setup_logging.connect
def _setup_logging(**_: Any) -> None:
    configure_logging(settings.log_level)


@worker_process_init.connect
def _setup_tracing(**_: Any) -> None:
    from app.infrastructure.telemetry import configure_tracing

    configure_tracing(settings, service="incidentiq-worker")


@worker_ready.connect
def _serve_metrics(**_: Any) -> None:
    """Expose the combined metrics of all worker processes to Prometheus."""
    if settings.worker_metrics_port is None or "PROMETHEUS_MULTIPROC_DIR" not in os.environ:
        return
    registry = CollectorRegistry()
    MultiProcessCollector(registry)
    start_http_server(settings.worker_metrics_port, registry=registry)


@task_prerun.connect
def _bind_request_id(task: Any, task_id: str, **_: Any) -> None:
    """Carry the API request id into worker logs, so one id follows the whole flow."""
    request_id_var.set((task.request.headers or {}).get("request_id") or task_id)


@task_postrun.connect
def _unbind_request_id(**_: Any) -> None:
    request_id_var.set(None)
