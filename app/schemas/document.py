import uuid
from datetime import datetime

from app.core.constants import DocumentType, ProcessingStatus
from app.schemas.common import ORMModel


class DocumentRead(ORMModel):
    id: uuid.UUID
    title: str
    doc_type: DocumentType
    service_id: uuid.UUID | None
    allowed_roles: list[str]
    latest_version: int
    active_version_id: uuid.UUID | None
    created_at: datetime


class DocumentVersionRead(ORMModel):
    id: uuid.UUID
    version: int
    filename: str
    size_bytes: int
    status: ProcessingStatus
    error: str | None
    chunk_count: int
    embedding_model: str | None
    created_at: datetime


class DocumentDetail(DocumentRead):
    versions: list[DocumentVersionRead]
