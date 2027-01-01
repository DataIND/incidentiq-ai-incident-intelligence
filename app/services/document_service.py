import hashlib
import logging
import uuid
from pathlib import PurePath

from sqlalchemy import select

from app.core.config import Settings
from app.core.constants import DocumentType, ProcessingStatus, TaskName
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationFailedError,
)
from app.core.permissions import ADMIN_ROLE
from app.infrastructure.unit_of_work import UnitOfWork
from app.ingestion.documents.parsers import CONTENT_TYPES, detect_extension
from app.integrations.storage.base import ObjectStorage
from app.models.document import Document, DocumentVersion
from app.models.role import Role
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.service_registry import ServiceRegistry

logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, uow: UnitOfWork, settings: Settings, storage: ObjectStorage) -> None:
        self.uow = uow
        self.settings = settings
        self.storage = storage
        self.documents = DocumentRepository(uow.session)

    async def create(
        self,
        *,
        title: str,
        doc_type: DocumentType,
        service: str | None,
        allowed_roles: list[str],
        filename: str,
        data: bytes,
        actor: User,
    ) -> Document:
        found_service, _ = await ServiceRegistry(self.uow).resolve(service, None)
        await self._check_roles(allowed_roles, actor)
        document = Document(
            title=title,
            doc_type=doc_type,
            service_id=found_service.id if found_service else None,
            allowed_roles=sorted(set(allowed_roles)),
            created_by_id=actor.id,
            latest_version=0,
        )
        self.documents.add(document)
        await self.uow.session.flush()
        await self._add_version(document, filename, data, actor)
        return document

    async def add_version(
        self, document_id: uuid.UUID, *, filename: str, data: bytes, actor: User
    ) -> Document:
        await self.get(document_id, actor)
        document = await self.documents.get(document_id, for_update=True)
        if document is None:
            raise NotFoundError("Document not found")
        await self._add_version(document, filename, data, actor)
        return document

    async def get(self, document_id: uuid.UUID, user: User) -> Document:
        document = await self.documents.get_visible(document_id, user.role.name)
        if document is None:
            # The same answer for missing and restricted, so titles do not leak.
            raise NotFoundError("Document not found")
        return document

    async def delete(self, document_id: uuid.UUID, *, actor: User) -> None:
        document = await self.get(document_id, actor)
        keys = [version.storage_key for version in await self.documents.versions(document_id)]
        await self.uow.session.delete(document)
        self.uow.audit(
            "document.deleted", "document", document_id, actor_id=actor.id, title=document.title
        )
        await self.uow.commit()
        for key in keys:
            try:
                await self.storage.delete(key)
            except Exception:
                logger.exception("storage_delete_failed", extra={"key": key})

    async def _add_version(
        self, document: Document, filename: str, data: bytes, actor: User
    ) -> None:
        if len(data) > self.settings.max_upload_bytes:
            raise PayloadTooLargeError("The document is too large")
        name = PurePath(filename.replace("\\", "/")).name[:255]
        extension = detect_extension(name, data)
        checksum = hashlib.sha256(data).hexdigest()
        duplicate = await self.uow.session.scalar(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == document.id,
                DocumentVersion.checksum == checksum,
                DocumentVersion.version == document.latest_version,
                DocumentVersion.status != ProcessingStatus.FAILED,
            )
        )
        if duplicate:
            raise ConflictError("This file is already the latest version")
        document.latest_version += 1
        version = DocumentVersion(
            id=uuid.uuid4(),
            document_id=document.id,
            version=document.latest_version,
            filename=name,
            content_type=CONTENT_TYPES[extension],
            storage_key=f"documents/{document.id}/{uuid.uuid4()}{extension}",
            checksum=checksum,
            size_bytes=len(data),
        )
        self.uow.session.add(version)
        await self.storage.put(version.storage_key, data, content_type=version.content_type)
        self.uow.audit(
            "document.uploaded",
            "document",
            document.id,
            actor_id=actor.id,
            version=version.version,
            filename=name,
        )
        self.uow.enqueue(TaskName.PROCESS_DOCUMENT, str(version.id))
        await self.uow.commit()

    async def _check_roles(self, names: list[str], actor: User) -> None:
        known = set((await self.uow.session.scalars(select(Role.name))).all())
        if unknown := sorted(set(names) - known):
            raise ValidationFailedError(f"Unknown roles: {', '.join(unknown)}")
        if names and actor.role.name not in {*names, ADMIN_ROLE}:
            raise ValidationFailedError("Include your own role, or you could not open the document")
