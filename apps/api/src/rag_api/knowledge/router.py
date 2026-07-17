from collections.abc import Callable
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.router import get_current_user
from rag_api.core.config import Settings, get_settings
from rag_api.core.database import get_session
from rag_api.core.models import Document, IngestionJob, KnowledgeBase, User
from rag_api.knowledge.schemas import (
    DocumentPublic,
    JobPublic,
    KnowledgeBaseCreate,
    KnowledgeBasePublic,
    KnowledgeBaseUpdate,
)
from rag_api.knowledge.service import (
    assert_knowledge_base_owner,
    get_owned_document,
    get_owned_job,
)
from rag_api.knowledge.storage import (
    FileTooLargeError,
    LocalFileStorage,
    UnsupportedFileError,
)
from rag_api.ingestion.tasks import enqueue_document

router = APIRouter(tags=["knowledge"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def get_document_enqueuer() -> Callable[[UUID], str]:
    return enqueue_document


EnqueueDependency = Annotated[
    Callable[[UUID], str], Depends(get_document_enqueuer)
]


def _storage(settings: Settings) -> LocalFileStorage:
    return LocalFileStorage(settings.storage_path, settings.max_upload_mb)


def _document_public(document: Document, job: IngestionJob) -> DocumentPublic:
    return DocumentPublic(
        id=document.id,
        knowledge_base_id=document.knowledge_base_id,
        original_name=document.original_name,
        media_type=document.media_type,
        size_bytes=document.size_bytes,
        content_hash=document.content_hash,
        status=document.status,
        error_message=document.error_message,
        job_id=job.id,
        created_at=document.created_at,
    )


@router.post(
    "/api/knowledge-bases",
    response_model=KnowledgeBasePublic,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    session: SessionDependency,
    current_user: CurrentUser,
) -> KnowledgeBase:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty")
    knowledge_base = KnowledgeBase(
        user_id=current_user.id,
        name=name,
        description=payload.description,
    )
    session.add(knowledge_base)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="Knowledge base name already exists"
        ) from error
    return knowledge_base


@router.get("/api/knowledge-bases", response_model=list[KnowledgeBasePublic])
async def list_knowledge_bases(
    session: SessionDependency, current_user: CurrentUser
) -> list[KnowledgeBase]:
    return list(
        (
            await session.scalars(
                select(KnowledgeBase)
                .where(KnowledgeBase.user_id == current_user.id)
                .order_by(KnowledgeBase.created_at)
            )
        ).all()
    )


@router.get(
    "/api/knowledge-bases/{knowledge_base_id}",
    response_model=KnowledgeBasePublic,
)
async def get_knowledge_base(
    knowledge_base_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> KnowledgeBase:
    return await assert_knowledge_base_owner(
        session, current_user.id, knowledge_base_id
    )


@router.patch(
    "/api/knowledge-bases/{knowledge_base_id}",
    response_model=KnowledgeBasePublic,
)
async def update_knowledge_base(
    knowledge_base_id: UUID,
    payload: KnowledgeBaseUpdate,
    session: SessionDependency,
    current_user: CurrentUser,
) -> KnowledgeBase:
    knowledge_base = await assert_knowledge_base_owner(
        session, current_user.id, knowledge_base_id
    )
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Name cannot be empty")
        knowledge_base.name = name
    if "description" in payload.model_fields_set:
        knowledge_base.description = payload.description
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="Knowledge base name already exists"
        ) from error
    return knowledge_base


@router.delete(
    "/api/knowledge-bases/{knowledge_base_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_base(
    knowledge_base_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    settings: SettingsDependency,
) -> None:
    knowledge_base = await assert_knowledge_base_owner(
        session, current_user.id, knowledge_base_id
    )
    paths = (
        await session.scalars(
            select(Document.storage_path).where(
                Document.knowledge_base_id == knowledge_base.id
            )
        )
    ).all()
    await session.delete(knowledge_base)
    await session.commit()
    storage = _storage(settings)
    for path in paths:
        storage.delete(path)


@router.post(
    "/api/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentPublic,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    knowledge_base_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    settings: SettingsDependency,
    enqueue: EnqueueDependency,
    file: Annotated[UploadFile, File()],
) -> DocumentPublic:
    await assert_knowledge_base_owner(session, current_user.id, knowledge_base_id)
    document_id = uuid4()
    storage = _storage(settings)
    try:
        stored = await storage.save_with_metadata(
            file, current_user.id, document_id
        )
    except (UnsupportedFileError, FileTooLargeError) as error:
        raise HTTPException(
            status_code=422, detail="Unsupported or oversized file"
        ) from error

    duplicate = await session.scalar(
        select(Document.id).where(
            Document.knowledge_base_id == knowledge_base_id,
            Document.content_hash == stored.content_hash,
        )
    )
    if duplicate is not None:
        storage.delete(stored.path)
        raise HTTPException(status_code=409, detail="Document already exists")

    document = Document(
        id=document_id,
        knowledge_base_id=knowledge_base_id,
        original_name=stored.original_name,
        storage_path=str(stored.path),
        media_type=stored.media_type,
        size_bytes=stored.size_bytes,
        content_hash=stored.content_hash,
        status="queued",
    )
    job = IngestionJob(document_id=document_id, stage="validating", progress=0)
    session.add_all([document, job])
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        storage.delete(stored.path)
        raise HTTPException(
            status_code=409, detail="Document already exists"
        ) from error
    enqueue(document.id)
    return _document_public(document, job)


@router.get(
    "/api/knowledge-bases/{knowledge_base_id}/documents",
    response_model=list[DocumentPublic],
)
async def list_documents(
    knowledge_base_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> list[DocumentPublic]:
    await assert_knowledge_base_owner(session, current_user.id, knowledge_base_id)
    rows = (
        await session.execute(
            select(Document, IngestionJob)
            .join(IngestionJob, IngestionJob.document_id == Document.id)
            .where(Document.knowledge_base_id == knowledge_base_id)
            .order_by(Document.created_at)
        )
    ).all()
    return [_document_public(document, job) for document, job in rows]


@router.get("/api/documents/{document_id}", response_model=DocumentPublic)
async def get_document(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> DocumentPublic:
    document, job = await get_owned_document(
        session, current_user.id, document_id
    )
    return _document_public(document, job)


@router.delete(
    "/api/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    settings: SettingsDependency,
) -> None:
    document, _ = await get_owned_document(session, current_user.id, document_id)
    storage_path = document.storage_path
    await session.delete(document)
    await session.commit()
    _storage(settings).delete(storage_path)


@router.get("/api/jobs/{job_id}", response_model=JobPublic)
async def get_job(
    job_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> IngestionJob:
    job, _ = await get_owned_job(session, current_user.id, job_id)
    return job


@router.post(
    "/api/jobs/{job_id}/retry",
    response_model=JobPublic,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_job(
    job_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    enqueue: EnqueueDependency,
) -> IngestionJob:
    job, document = await get_owned_job(session, current_user.id, job_id)
    if document.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed jobs can retry")
    document.status = "queued"
    document.error_message = None
    job.stage = "validating"
    job.progress = 0
    job.error_message = None
    await session.commit()
    enqueue(document.id)
    return job
