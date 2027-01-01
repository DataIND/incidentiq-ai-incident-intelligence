import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, UploadFile, status

from app.core.constants import DocumentType
from app.core.permissions import Permission
from app.dependencies import ContainerDep, PageParams, UoW, require
from app.models.user import User
from app.schemas.common import Page
from app.schemas.document import DocumentDetail, DocumentRead, DocumentVersionRead
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])
Reader = Annotated[User, Depends(require(Permission.DOCUMENT_READ))]
Writer = Annotated[User, Depends(require(Permission.DOCUMENT_WRITE))]


def get_service(uow: UoW, container: ContainerDep) -> DocumentService:
    return DocumentService(uow, container.settings, container.storage)


Service = Annotated[DocumentService, Depends(get_service)]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile,
    documents: Service,
    actor: Writer,
    title: Annotated[str, Form(min_length=1, max_length=300)],
    doc_type: Annotated[DocumentType, Form()] = DocumentType.RUNBOOK,
    service: Annotated[str | None, Form()] = None,
    allowed_roles: Annotated[
        str, Form(description="Comma-separated role names; empty for everyone")
    ] = "",
) -> DocumentRead:
    """Stores a PDF, DOCX, TXT or Markdown file and queues it for indexing."""
    document = await documents.create(
        title=title,
        doc_type=doc_type,
        service=service,
        allowed_roles=[name.strip() for name in allowed_roles.split(",") if name.strip()],
        filename=file.filename or "",
        data=await file.read(),
        actor=actor,
    )
    return DocumentRead.model_validate(document)


@router.post("/{document_id}/versions", status_code=status.HTTP_202_ACCEPTED)
async def upload_version(
    document_id: uuid.UUID, file: UploadFile, documents: Service, actor: Writer
) -> DocumentRead:
    """Uploads a new version. Search keeps using the old one until this is ready."""
    document = await documents.add_version(
        document_id, filename=file.filename or "", data=await file.read(), actor=actor
    )
    return DocumentRead.model_validate(document)


@router.get("")
async def list_documents(
    documents: Service,
    user: Reader,
    page: PageParams,
    doc_type: DocumentType | None = None,
    service_id: uuid.UUID | None = None,
) -> Page[DocumentRead]:
    items, total = await documents.documents.search(
        role=user.role.name,
        doc_type=doc_type,
        service_id=service_id,
        limit=page.limit,
        offset=page.offset,
    )
    return Page(
        items=[DocumentRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{document_id}")
async def get_document(document_id: uuid.UUID, documents: Service, user: Reader) -> DocumentDetail:
    document = await documents.get(document_id, user)
    versions = await documents.documents.versions(document_id)
    return DocumentDetail(
        **DocumentRead.model_validate(document).model_dump(),
        versions=[DocumentVersionRead.model_validate(version) for version in versions],
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, documents: Service, actor: Writer) -> None:
    await documents.delete(document_id, actor=actor)
