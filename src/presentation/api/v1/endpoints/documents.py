"""
Document Endpoints — Presentation Layer (Phase 2 + Phase 3 auto-index)

POST   /documents          → Upload, ingest, and auto-index a document
GET    /documents          → List all documents (paginated)
GET    /documents/{id}     → Retrieve document detail + chunks
DELETE /documents/{id}     → Delete document + chunks + vector index
"""

import logging

from fastapi import APIRouter, Depends, File, Query, UploadFile, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.services.bm25_service import BM25Service
from src.application.services.document_service import DocumentService
from src.application.services.embedding_service import EmbeddingService
from src.application.services.hybrid_service import HybridService
from src.application.services.ingestion_service import IngestionService
from src.application.services.reranker_service import RerankerService
from src.application.services.retrieval_service import RetrievalService
from src.application.services.vector_service import VectorService
from src.application.use_cases import DeleteDocumentUseCase, IngestDocumentUseCase
from src.core.config import settings
from src.infrastructure.database import get_db_session
from src.infrastructure.qdrant import qdrant_repo
from src.infrastructure.repositories.document_repository import (
    SQLAlchemyDocumentRepository,
)
from src.infrastructure.repositories.qdrant_repository import QdrantVectorRepository
from src.presentation.schemas import (
    ChunkResponse,
    DeleteResponse,
    DocumentDetailResponse,
    DocumentListItem,
    DocumentListResponse,
    DocumentUploadResponse,
    ErrorResponse,
)

logger = logging.getLogger("chronos.presentation.documents")
router = APIRouter()

# Loading transformer models can take seconds and consume substantial memory.
# Reuse one model instance across requests and background indexing jobs.
_embedding_service = EmbeddingService()
_reranker_service = RerankerService()


# ─────────────────────────────────────────────────────────────────────────────
# Dependency Providers
# ─────────────────────────────────────────────────────────────────────────────


def get_document_repository(
    session: AsyncSession = Depends(get_db_session),
) -> SQLAlchemyDocumentRepository:
    return SQLAlchemyDocumentRepository(session=session)


def get_document_service(
    repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
) -> DocumentService:
    return DocumentService(document_repository=repo)


def _build_retrieval_service(
    doc_service: DocumentService,
) -> RetrievalService:
    """Assemble RetrievalService with singletons for embedding/reranking."""
    return RetrievalService(
        document_service=doc_service,
        embedding_service=_embedding_service,
        vector_service=VectorService(vector_repository=qdrant_repo),
        bm25_service=BM25Service(),
        hybrid_service=HybridService(),
        reranker_service=_reranker_service,
    )


def get_ingestion_service(
    repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
    doc_service: DocumentService = Depends(get_document_service),
) -> IngestionService:
    """IngestionService wired with optional auto-indexing via RetrievalService."""
    retrieval = _build_retrieval_service(doc_service)
    return IngestionService(
        document_repository=repo,
        retrieval_service=retrieval,
    )


def get_ingest_use_case(
    service: IngestionService = Depends(get_ingestion_service),
) -> IngestDocumentUseCase:
    return IngestDocumentUseCase(ingestion_service=service)


def get_delete_use_case(
    service: DocumentService = Depends(get_document_service),
) -> DeleteDocumentUseCase:
    return DeleteDocumentUseCase(document_service=service)


async def run_background_indexing(document_id: str, version: int) -> None:
    """
    Background task executing both Qdrant vector indexing and Neo4j graph indexing.
    This offloads slow SentenceTransformer embedding calls from the request lifecycle.
    """
    logger.info(f"Background task starting: Qdrant vector indexing for document {document_id}")
    try:
        from src.infrastructure.database import db

        async with db.session() as session:
            repo = SQLAlchemyDocumentRepository(session)
            doc_service = DocumentService(document_repository=repo)
            retrieval_service = _build_retrieval_service(doc_service)
            await retrieval_service.index_document(document_id)
        logger.info(f"Background task complete: Qdrant vector indexing for document {document_id}")
    except Exception as e:
        logger.error(f"Background Qdrant vector indexing failed for document {document_id}: {e}")

    # Process Knowledge Graph indexing next
    await run_background_graph_indexing(document_id, version)


async def run_background_graph_indexing(document_id: str, version: int) -> None:
    """
    Safely execute the Knowledge Graph construction inside a dedicated DB session.
    Prevents closing parent request-scope SQLAlchemy session.
    """
    from src.infrastructure.database import db
    from src.infrastructure.repositories.document_repository import SQLAlchemyDocumentRepository
    from src.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
    from src.application.services.graph_index_service import GraphIndexService
    from src.application.services.generation_service import GenerationService

    logger.info(f"Background task starting: Graph indexing for document {document_id}")
    from src.infrastructure.neo4j_client import neo4j_client

    if not neo4j_client.is_available:
        logger.info(
            "Skipping LLM graph extraction for %s because Neo4j is unavailable",
            document_id,
        )
        return

    try:
        async with db.session() as session:
            repo = SQLAlchemyDocumentRepository(session)
            graph_repo = Neo4jGraphRepository()
            index_service = GraphIndexService(
                document_repository=repo,
                graph_repository=graph_repo,
                generation_service=GenerationService(),
            )
            chunks = await repo.get_chunks(document_id)
            await index_service.index_document(document_id, chunks, version=version)
    except Exception as e:
        logger.error(f"Background graph indexing task failed for document {document_id}: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid file type or empty file"},
        413: {"model": ErrorResponse, "description": "File exceeds size limit"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
    summary="Upload, Ingest, and Auto-Index a Document",
    description=(
        "Upload a PDF, DOCX, TXT, or Markdown file. "
        "The pipeline validates, parses, cleans, chunks, persists the document in SQLite, "
        "and automatically indexes all chunks in the Qdrant vector store. "
        "Returns full document metadata and chunk statistics on success."
    ),
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Document file to upload and ingest"),
    use_case: IngestDocumentUseCase = Depends(get_ingest_use_case),
    session: AsyncSession = Depends(get_db_session),
) -> DocumentUploadResponse:
    logger.info(
        f"Upload request: {file.filename}",
        extra={"doc_filename": file.filename, "content_type": file.content_type},
    )

    file_bytes = await file.read()

    document = await use_case.execute(
        filename=file.filename or "unnamed",
        file_bytes=file_bytes,
        content_type=file.content_type or "",
    )

    # Release SQLite's write lock before any slow embedding work begins.
    await session.commit()

    # Queue indexing tasks asynchronously in background
    if settings.APP_ENV != "testing":
        background_tasks.add_task(
            run_background_indexing,
            document.id,
            document.graph_version + 1,
        )

    return DocumentUploadResponse(
        id=document.id,
        filename=document.filename,
        file_type=document.file_type.value,
        file_size_bytes=document.file_size_bytes,
        status=document.status.value,
        total_chunks=document.total_chunks,
        total_pages=document.total_pages,
        total_words=document.total_words,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List All Documents",
    description="Returns a paginated list of all ingested documents with summary metadata.",
)
async def list_documents(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(50, ge=1, le=200, description="Maximum records to return"),
    service: DocumentService = Depends(get_document_service),
) -> DocumentListResponse:
    documents = await service.list_documents(skip=skip, limit=limit)
    total = await service.get_total_count()

    items = [
        DocumentListItem(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type.value,
            file_size_bytes=doc.file_size_bytes,
            status=doc.status.value,
            total_chunks=doc.total_chunks,
            total_pages=doc.total_pages,
            total_words=doc.total_words,
            created_at=doc.created_at,
        )
        for doc in documents
    ]

    return DocumentListResponse(total=total, skip=skip, limit=limit, items=items)


@router.get(
    "/documents/{document_id}",
    response_model=DocumentDetailResponse,
    responses={404: {"model": ErrorResponse, "description": "Document not found"}},
    summary="Retrieve Document with Chunks",
    description="Returns full document metadata along with all extracted text chunks.",
)
async def get_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetailResponse:
    document = await service.get_document(document_id)
    chunks = await service.get_document_chunks(document_id)

    return DocumentDetailResponse(
        id=document.id,
        filename=document.filename,
        file_type=document.file_type.value,
        file_size_bytes=document.file_size_bytes,
        status=document.status.value,
        total_chunks=document.total_chunks,
        total_pages=document.total_pages,
        total_words=document.total_words,
        error_message=document.error_message,
        created_at=document.created_at,
        updated_at=document.updated_at,
        chunks=[
            ChunkResponse(
                id=c.id,
                document_id=c.document_id,
                chunk_index=c.chunk_index,
                text=c.text,
                page_number=c.page_number,
                word_count=c.word_count,
                created_at=c.created_at,
            )
            for c in chunks
        ],
    )


@router.delete(
    "/documents/{document_id}",
    response_model=DeleteResponse,
    responses={404: {"model": ErrorResponse, "description": "Document not found"}},
    summary="Delete a Document",
    description=(
        "Permanently removes a document, all its text chunks, "
        "and its vector index from the Qdrant store."
    ),
)
async def delete_document(
    document_id: str,
    use_case: DeleteDocumentUseCase = Depends(get_delete_use_case),
) -> DeleteResponse:
    await use_case.execute(document_id)

    # Best-effort vector cleanup — does not fail the response if vectors already absent
    try:
        await qdrant_repo.delete_document_vectors(document_id)
    except Exception as e:
        logger.warning(f"Vector cleanup failed for {document_id}: {e}")

    # Best-effort Graph cleanup
    try:
        from src.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
        graph_repo = Neo4jGraphRepository()
        await graph_repo.delete_document_graph(document_id)
    except Exception as e:
        logger.warning(f"Graph database cleanup failed for document {document_id}: {e}")

    return DeleteResponse(
        success=True,
        message=f"Document '{document_id}' and all its data have been deleted.",
        document_id=document_id,
    )
