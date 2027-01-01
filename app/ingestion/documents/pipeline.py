"""Background processing of an uploaded document version."""

import asyncio
import logging
import uuid
from datetime import timedelta

from app.container import Container
from app.core.constants import ProcessingStatus
from app.core.exceptions import ValidationFailedError
from app.core.redaction import redact
from app.core.tokens import estimate_tokens
from app.ingestion.documents.chunker import chunk_text
from app.ingestion.documents.embedders import embed_chunks
from app.ingestion.documents.parsers import extract_text
from app.llm.base import LLMPermanentError
from app.models.document import DocumentChunk, DocumentVersion
from app.repositories.document_repository import DocumentRepository

logger = logging.getLogger(__name__)
STALE_AFTER = timedelta(minutes=30)


class DocumentPipeline:
    def __init__(self, container: Container) -> None:
        self.container = container

    async def process(self, version_id: uuid.UUID) -> None:
        """Extract, chunk, embed and activate one version.

        Slow work runs outside any transaction. A temporary failure puts the version
        back to pending and is raised, so that the task is retried.
        """
        async with self.container.unit_of_work() as uow:
            version = await DocumentRepository(uow.session).claim_version(
                version_id, stale_after=STALE_AFTER
            )
            await uow.commit()
        if version is None:
            logger.info("document_not_claimable", extra={"version_id": str(version_id)})
            return
        try:
            chunks = await self._build_chunks(version)
        except (ValidationFailedError, LLMPermanentError) as exc:
            await self._set_status(version_id, ProcessingStatus.FAILED, str(exc))
            return
        except Exception as exc:
            await self._set_status(version_id, ProcessingStatus.PENDING, repr(exc)[:500])
            raise
        await self._activate(version, chunks)

    async def _build_chunks(self, version: DocumentVersion) -> list[DocumentChunk]:
        settings = self.container.settings
        data = await self.container.storage.get(version.storage_key)
        text = await asyncio.to_thread(extract_text, version.filename, data)
        chunks = chunk_text(
            redact(text),
            max_tokens=settings.chunk_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        )
        vectors = await embed_chunks(
            self.container.embeddings, chunks, batch_size=settings.embedding_batch_size
        )
        return [
            DocumentChunk(
                document_id=version.document_id,
                version_id=version.id,
                position=position,
                heading=chunk.heading,
                content=chunk.content,
                token_count=estimate_tokens(chunk.content),
                embedding=vector,
            )
            for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]

    async def _activate(self, version: DocumentVersion, chunks: list[DocumentChunk]) -> None:
        async with self.container.unit_of_work() as uow:
            repository = DocumentRepository(uow.session)
            document = await repository.get(version.document_id, for_update=True)
            if document is None:
                return  # deleted while it was being processed
            await repository.replace_chunks(version.id, chunks)
            current = await uow.session.get(DocumentVersion, version.id)
            assert current is not None  # noqa: S101 - cascades with the locked document
            current.status = ProcessingStatus.READY
            current.chunk_count = len(chunks)
            current.embedding_model = self.container.embeddings.model
            # A slow old version must not replace a newer one that finished first.
            active = (
                await uow.session.get(DocumentVersion, document.active_version_id)
                if document.active_version_id
                else None
            )
            if active is None or active.version < current.version:
                document.active_version_id = current.id
            await uow.commit()
        logger.info("document_ready", extra={"version_id": str(version.id), "chunks": len(chunks)})

    async def _set_status(
        self, version_id: uuid.UUID, status: ProcessingStatus, error: str
    ) -> None:
        async with self.container.unit_of_work() as uow:
            version = await uow.session.get(DocumentVersion, version_id)
            if version is not None:
                version.status = status
                version.error = error
                await uow.commit()
