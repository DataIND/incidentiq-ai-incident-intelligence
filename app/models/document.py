import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import EMBEDDING_DIMENSIONS, DocumentType, ProcessingStatus
from app.models.base import Base, TimestampMixin, UUIDMixin, enum_type, fk


class Document(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "documents"

    title: Mapped[str] = mapped_column(String(300))
    doc_type: Mapped[DocumentType] = mapped_column(enum_type(DocumentType))
    service_id: Mapped[uuid.UUID | None] = fk("services.id", ondelete="SET NULL")
    # Role names allowed to read the document. Empty means everyone with document:read.
    allowed_roles: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
    created_by_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=False)
    latest_version: Mapped[int] = mapped_column(default=0)
    # Search serves this version, so a failed re-upload never breaks retrieval.
    # No foreign key: it would be circular with document_versions.document_id.
    active_version_id: Mapped[uuid.UUID | None]


class DocumentVersion(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version"),)

    document_id: Mapped[uuid.UUID] = fk("documents.id", ondelete="CASCADE", index=False)
    version: Mapped[int]
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(128))
    storage_key: Mapped[str] = mapped_column(String(500))
    checksum: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    status: Mapped[ProcessingStatus] = mapped_column(
        enum_type(ProcessingStatus), default=ProcessingStatus.PENDING, index=True
    )
    error: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(128))


class DocumentChunk(UUIDMixin, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("version_id", "position"),
        Index("ix_document_chunks_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[uuid.UUID] = fk("documents.id", ondelete="CASCADE")
    version_id: Mapped[uuid.UUID] = fk("document_versions.id", ondelete="CASCADE", index=False)
    position: Mapped[int]
    heading: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIMENSIONS), deferred=True)
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', heading), 'A') || "
            "setweight(to_tsvector('english', content), 'B')",
            persisted=True,
        ),
        deferred=True,
    )
