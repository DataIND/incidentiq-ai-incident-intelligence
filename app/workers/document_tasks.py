import uuid
from typing import Any

from app.container import Container
from app.core.constants import TaskName
from app.ingestion.documents.pipeline import DocumentPipeline
from app.workers.celery_app import celery_app
from app.workers.runtime import run


@celery_app.task(
    name=TaskName.PROCESS_DOCUMENT.value,
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=10,
    retry_backoff_max=300,
    max_retries=5,
)
def process_document(_: Any, version_id: str) -> None:
    async def handler(container: Container) -> None:
        await DocumentPipeline(container).process(uuid.UUID(version_id))

    run(handler)
