from collections.abc import Callable
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.router import get_current_user
from rag_api.core.config import Settings, get_settings
from rag_api.core.database import get_session
from rag_api.core.models import Document, DocumentChunk, IngestionJob, KnowledgeBase, User
from rag_api.ingestion.tasks import enqueue_document
from rag_api.knowledge.schemas import (
    DocumentDetail,
    DocumentPublic,
    JobPublic,
    KnowledgeBaseCreate,
    KnowledgeBasePublic,
    KnowledgeBaseUpdate,
    SegmentPublic,
)
from rag_api.knowledge.service import (
    assert_knowledge_base_accessible,
    assert_knowledge_base_owner,
    get_owned_document,
    get_owned_job,
)
from rag_api.knowledge.storage import (
    FileTooLargeError,
    LocalFileStorage,
    UnsupportedFileError,
)

router = APIRouter(tags=["knowledge"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def get_document_enqueuer() -> Callable[..., str]:
    return enqueue_document


EnqueueDependency = Annotated[Callable[..., str], Depends(get_document_enqueuer)]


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


def _validate_chunk_settings(chunk_size: int, overlap: int) -> None:
    if overlap >= chunk_size:
        raise HTTPException(
            status_code=422, detail="overlap must be smaller than chunk_size"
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
    _validate_chunk_settings(payload.chunk_size, payload.overlap)
    if payload.is_public and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can publish knowledge bases")
    knowledge_base = KnowledgeBase(
        user_id=current_user.id,
        name=name,
        description=payload.description,
        category=payload.category,
        chunk_size=payload.chunk_size,
        overlap=payload.overlap,
        is_public=payload.is_public if current_user.role == "admin" else False,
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
    session: SessionDependency,
    current_user: CurrentUser,
    include_public: bool = Query(default=False),
) -> list[KnowledgeBase]:
    if include_public:
        statement = (
            select(KnowledgeBase)
            .where(
                or_(
                    KnowledgeBase.user_id == current_user.id,
                    KnowledgeBase.is_public.is_(True),
                )
            )
            .order_by(KnowledgeBase.created_at)
        )
    else:
        statement = (
            select(KnowledgeBase)
            .where(KnowledgeBase.user_id == current_user.id)
            .order_by(KnowledgeBase.created_at)
        )
    return list((await session.scalars(statement)).all())


@router.get(
    "/api/knowledge-bases/{knowledge_base_id}",
    response_model=KnowledgeBasePublic,
)
async def get_knowledge_base(
    knowledge_base_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> KnowledgeBase:
    return await assert_knowledge_base_accessible(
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
    if "category" in payload.model_fields_set:
        knowledge_base.category = payload.category
    chunk_size = (
        payload.chunk_size
        if payload.chunk_size is not None
        else knowledge_base.chunk_size
    )
    overlap = (
        payload.overlap if payload.overlap is not None else knowledge_base.overlap
    )
    if payload.chunk_size is not None or payload.overlap is not None:
        _validate_chunk_settings(chunk_size, overlap)
        knowledge_base.chunk_size = chunk_size
        knowledge_base.overlap = overlap
    if payload.is_public is not None:
        if current_user.role != "admin":
            raise HTTPException(
                status_code=403, detail="Only admin can publish knowledge bases"
            )
        knowledge_base.is_public = payload.is_public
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


@router.get("/api/documents/{document_id}/detail", response_model=DocumentDetail)
async def get_document_detail(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
) -> DocumentDetail:
    document, job = await get_owned_document(
        session, current_user.id, document_id
    )
    segment_count = await session.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
    )
    base = _document_public(document, job)
    return DocumentDetail(
        **base.model_dump(),
        parsed_text=document.parsed_text,
        segment_count=int(segment_count or 0),
        stage=job.stage,
        progress=job.progress,
    )


@router.get(
    "/api/documents/{document_id}/segments",
    response_model=list[SegmentPublic],
)
async def list_document_segments(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[SegmentPublic]:
    await get_owned_document(session, current_user.id, document_id)
    chunks = (
        await session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.start_char)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return [
        SegmentPublic(
            id=chunk.id,
            document_id=chunk.document_id,
            content=chunk.content,
            page_number=chunk.page_number,
            section_title=chunk.section_title,
            start_char=chunk.start_char,
            end_char=chunk.end_char,
            has_embedding=chunk.embedding is not None and len(chunk.embedding) > 0,
        )
        for chunk in chunks
    ]


async def _enqueue_pipeline_stage(
    session: AsyncSession,
    current_user: User,
    document_id: UUID,
    enqueue: Callable[..., str],
    mode: str,
) -> JobPublic:
    document, job = await get_owned_document(session, current_user.id, document_id)
    document.status = "queued"
    document.error_message = None
    job.stage = "validating"
    job.progress = 0
    job.error_message = None
    await session.commit()
    enqueue(document.id, mode)
    return JobPublic.model_validate(job)


@router.post(
    "/api/documents/{document_id}/reparse",
    response_model=JobPublic,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reparse_document(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    enqueue: EnqueueDependency,
) -> JobPublic:
    return await _enqueue_pipeline_stage(
        session, current_user, document_id, enqueue, "parse"
    )


@router.post(
    "/api/documents/{document_id}/rechunk",
    response_model=JobPublic,
    status_code=status.HTTP_202_ACCEPTED,
)
async def rechunk_document(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    enqueue: EnqueueDependency,
) -> JobPublic:
    return await _enqueue_pipeline_stage(
        session, current_user, document_id, enqueue, "chunk"
    )


@router.post(
    "/api/documents/{document_id}/reembed",
    response_model=JobPublic,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reembed_document(
    document_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    enqueue: EnqueueDependency,
) -> JobPublic:
    return await _enqueue_pipeline_stage(
        session, current_user, document_id, enqueue, "embed"
    )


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
