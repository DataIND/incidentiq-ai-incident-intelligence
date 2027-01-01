import logging
from typing import Any

from app.container import Container
from app.core.constants import TaskName
from app.services.log_service import LogService
from app.workers.celery_app import celery_app
from app.workers.runtime import run

logger = logging.getLogger(__name__)


@celery_app.task(
    name=TaskName.INGEST_LOG_FILE.value,
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=10,
    max_retries=5,
)
def ingest_log_file(_: Any, key: str, service: str, environment: str) -> None:
    """Ingest an uploaded log file. Deduplication makes a retry harmless."""

    async def handler(container: Container) -> None:
        data = await container.storage.get(key)
        async with container.unit_of_work() as uow:
            totals = await LogService(uow, container.settings).ingest_file(
                data, service=service, environment=environment or None
            )
        await container.storage.delete(key)
        logger.info("log_file_ingested", extra={"key": key, **totals})

    run(handler)
