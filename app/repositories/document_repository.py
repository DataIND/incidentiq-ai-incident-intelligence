import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, delete, func, or_, select, true, update

from app.core.constants import DocumentType, ProcessingStatus
from app.core.permissions import ADMIN_ROLE
from app.models.document import Document, DocumentChunk, DocumentVersion
from app.repositories.base import Repository


def visible_to(role: str | None) -> ColumnElement[bool]:
    """Access filter. ``None`` means no specific reader: unrestricted documents only."""
    if role == ADMIN_ROLE:
        return true()
    unrestricted = func.cardinality(Document.allowed_roles) == 0
    return (
        unrestricted if role is None else or_(unrestricted, Document.allowed_roles.contains([role]))
    )


class DocumentRepository(Repository[Document]):
    model = Document

    async def get_visible(self, document_id: uuid.UUID, role: str) -> Document | None:
        query = select(Document).where(Document.id == document_id, visible_to(role))
        return await self.session.scalar(query)

    async def search(
        self,
        *,
        role: str,
        doc_type: DocumentType | None,
        service_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Document], int]:
        query = select(Document).where(visible_to(role))
        if doc_type:
            query = query.where(Document.doc_type == doc_type)
        if service_id:
            query = query.where(Document.service_id == service_id)
        query = query.order_by(Document.created_at.desc(), Document.id)
        return await self.paginate(query, limit=limit, offset=offset)

    async def versions(self, document_id: uuid.UUID) -> Sequence[DocumentVersion]:
        query = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
        )
        return (await self.session.scalars(query)).all()

    async def claim_version(
        self, version_id: uuid.UUID, *, stale_after: timedelta
    ) -> DocumentVersion | None:
        """Atomically take a version for processing, or None if another worker has it."""
        query = (
            update(DocumentVersion)
            .where(
                DocumentVersion.id == version_id,
                or_(
                    DocumentVersion.status == ProcessingStatus.PENDING,
                    (DocumentVersion.status == ProcessingStatus.PROCESSING)
                    & (DocumentVersion.updated_at < datetime.now(UTC) - stale_after),
                ),
            )
            .values(status=ProcessingStatus.PROCESSING, error=None, updated_at=datetime.now(UTC))
            .returning(DocumentVersion)
        )
        return await self.session.scalar(query)

    async def replace_chunks(self, version_id: uuid.UUID, chunks: list[DocumentChunk]) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.version_id == version_id)
        )
        self.session.add_all(chunks)
