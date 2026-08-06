import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.services.bm25_service import BM25Service
from src.application.services.document_service import DocumentService
from src.application.services.embedding_service import EmbeddingService
from src.application.services.hybrid_service import HybridService
from src.application.services.reranker_service import RerankerService
from src.application.services.retrieval_service import RetrievalService
from src.application.services.vector_service import VectorService
from src.core.exceptions import ApplicationException
from src.infrastructure.database import get_db_session
from src.infrastructure.qdrant import qdrant_repo
from src.infrastructure.repositories.document_repository import (
    SQLAlchemyDocumentRepository,
)
from src.infrastructure.repositories.qdrant_repository import QdrantVectorRepository
from src.presentation.schemas import (
    DeleteResponse,
    IndexReceipt,
    SearchRequest,
    SearchResponse,
    SearchResultItem,
)

logger = logging.getLogger("chronos.presentation.retrieval")
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Dependency Providers (Self-contained to prevent circular imports)
# ─────────────────────────────────────────────────────────────────────────────


def get_vector_repository() -> QdrantVectorRepository:
    """Provide the global Qdrant vector repository instance."""
    return qdrant_repo


def get_document_service_for_retrieval(
    session: AsyncSession = Depends(get_db_session),
) -> DocumentService:
    """Provide a DocumentService instance for retrieval operations."""
    repo = SQLAlchemyDocumentRepository(session=session)
    return DocumentService(document_repository=repo)


def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()


def get_vector_service(
    repo: QdrantVectorRepository = Depends(get_vector_repository),
) -> VectorService:
    return VectorService(vector_repository=repo)


def get_bm25_service() -> BM25Service:
    return BM25Service()


def get_hybrid_service() -> HybridService:
    return HybridService()


def get_reranker_service() -> RerankerService:
    return RerankerService()


def get_retrieval_service(
    doc_service: DocumentService = Depends(get_document_service_for_retrieval),
    embed_service: EmbeddingService = Depends(get_embedding_service),
    vector_service: VectorService = Depends(get_vector_service),
    bm25_service: BM25Service = Depends(get_bm25_service),
    hybrid_service: HybridService = Depends(get_hybrid_service),
    reranker_service: RerankerService = Depends(get_reranker_service),
) -> RetrievalService:
    """Assemble and provide RetrievalService facade."""
    return RetrievalService(
        document_service=doc_service,
        embedding_service=embed_service,
        vector_service=vector_service,
        bm25_service=bm25_service,
        hybrid_service=hybrid_service,
        reranker_service=reranker_service,
    )


# ─────────────────────────────────────────────────────────────────────────────
# APIs
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/documents/search",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"description": "Malformed query or invalid parameters"},
    },
    summary="Hybrid Retrieval Search",
    description=(
        "Executes a hybrid search query over the knowledge base. "
        "Retrieves candidates from dense similarity (0.7 weight) and BM25 lexical (0.3 weight), "
        "normalizes and fuses scores, and applies cross-encoder reranking before returning candidates."
    ),
)
async def search_documents(
    payload: SearchRequest,
    service: RetrievalService = Depends(get_retrieval_service),
) -> SearchResponse:
    results = await service.search(
        query=payload.query,
        limit=payload.limit,
        filter_document_id=payload.filter_document_id,
        dense_weight=payload.dense_weight,
        keyword_weight=payload.keyword_weight,
    )

    items = [
        SearchResultItem(
            chunk_id=res["chunk_id"],
            document_id=res["document_id"],
            text=res["text"],
            page_number=res["page_number"],
            chunk_index=res["chunk_index"],
            word_count=res["word_count"],
            filename=res["filename"],
            file_type=res["file_type"],
            dense_score=res["dense_score"],
            bm25_score=res["bm25_score"],
            score=res["score"],
            rerank_score=res["rerank_score"],
        )
        for res in results
    ]

    return SearchResponse(query=payload.query, results=items)


@router.post(
    "/documents/{document_id}/index",
    response_model=IndexReceipt,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"description": "Document not found in database"},
        400: {"description": "Document status is not 'ready'"},
    },
    summary="Index Document in Vector Store",
    description="Synchronously indexes all text chunks of a ready document in the Qdrant vector store.",
)
async def index_document(
    document_id: str,
    service: RetrievalService = Depends(get_retrieval_service),
) -> IndexReceipt:
    total_chunks = await service.index_document(document_id)
    return IndexReceipt(
        success=True,
        message=f"Document '{document_id}' successfully indexed in Qdrant.",
        document_id=document_id,
        total_chunks=total_chunks,
    )


@router.post(
    "/documents/{document_id}/reindex",
    response_model=IndexReceipt,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"description": "Document not found"},
    },
    summary="Reindex Document",
    description="Deletes existing document vectors in Qdrant and rebuilds the index.",
)
async def reindex_document(
    document_id: str,
    service: RetrievalService = Depends(get_retrieval_service),
) -> IndexReceipt:
    total_chunks = await service.reindex_document(document_id)
    return IndexReceipt(
        success=True,
        message=f"Document '{document_id}' successfully re-indexed in Qdrant.",
        document_id=document_id,
        total_chunks=total_chunks,
    )


@router.delete(
    "/documents/{document_id}/index",
    response_model=DeleteResponse,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"description": "Document not found"},
    },
    summary="Delete Document Index",
    description="Permanently deletes all vector indexes associated with this document from the vector store.",
)
async def delete_document_index(
    document_id: str,
    service: RetrievalService = Depends(get_retrieval_service),
) -> DeleteResponse:
    await service.delete_document_index(document_id)
    return DeleteResponse(
        success=True,
        message=f"Vector index for document '{document_id}' has been cleared from Qdrant.",
        document_id=document_id,
    )
