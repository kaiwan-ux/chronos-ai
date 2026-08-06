import logging
from fastapi import APIRouter, Depends, status, HTTPException, BackgroundTasks

from src.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
from src.infrastructure.repositories.document_repository import SQLAlchemyDocumentRepository
from src.presentation.api.v1.endpoints.documents import get_document_repository, run_background_graph_indexing
from src.application.services.graph_query_service import GraphQueryService
from src.presentation.schemas import (
    GraphIndexReceipt,
    GraphSearchRequest,
    GraphSearchResponse,
    GraphSearchResultItem,
    GraphStatisticsResponse,
    GraphDeleteResponse,
    ErrorResponse,
)

logger = logging.getLogger("chronos.presentation.graph")
router = APIRouter()

_STOP_WORDS = {
    "a", "an", "and", "are", "for", "from", "in", "is", "of", "on",
    "overview", "show", "the", "to", "what", "with",
}


async def _local_graph_results(
    query: str,
    doc_repo: SQLAlchemyDocumentRepository,
    limit: int,
) -> list[GraphSearchResultItem]:
    """Build a useful document/page graph when Neo4j is not configured."""
    documents = await doc_repo.list_all(limit=100)
    tokens = {
        token.strip(".,!?;:()[]{}").lower()
        for token in query.split()
        if len(token.strip(".,!?;:()[]{}")) > 1
    } - _STOP_WORDS

    matched: list[GraphSearchResultItem] = []
    overview: list[GraphSearchResultItem] = []
    for document in documents:
        chunks = await doc_repo.get_chunks(document.id)
        page_labels = []
        matching_labels = []
        for chunk in chunks:
            label = f"{document.filename} · page {chunk.page_number}"
            if label not in page_labels:
                page_labels.append(label)
            text_lower = chunk.text.lower()
            if tokens and any(token in text_lower for token in tokens):
                if label not in matching_labels:
                    matching_labels.append(label)

        overview.append(
            GraphSearchResultItem(
                entity_name=document.filename,
                entity_type="DOCUMENT",
                related_entities=page_labels[:8],
                relationships=["CONTAINS"] * min(len(page_labels), 8),
                score=1.0,
            )
        )
        if matching_labels:
            matched.append(
                GraphSearchResultItem(
                    entity_name=document.filename,
                    entity_type="DOCUMENT",
                    related_entities=matching_labels[:8],
                    relationships=["MATCHES"] * min(len(matching_labels), 8),
                    score=1.0,
                )
            )

    return (matched or overview)[:limit]


async def _local_graph_statistics(
    doc_repo: SQLAlchemyDocumentRepository,
) -> dict:
    documents = await doc_repo.list_all(limit=1000)
    chunk_count = 0
    for document in documents:
        chunk_count += len(await doc_repo.get_chunks(document.id))
    return {
        "node_count": len(documents) + chunk_count,
        "edge_count": chunk_count,
        "entity_type_distribution": {
            "DOCUMENT": len(documents),
            "CHUNK": chunk_count,
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# Dependency Providers
# ─────────────────────────────────────────────────────────────────────────────


def get_graph_repository() -> Neo4jGraphRepository:
    return Neo4jGraphRepository()


def get_graph_query_service(
    doc_repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
    graph_repo: Neo4jGraphRepository = Depends(get_graph_repository),
) -> GraphQueryService:
    return GraphQueryService(document_repository=doc_repo, graph_repository=graph_repo)


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/graph/index/{document_id}",
    response_model=GraphIndexReceipt,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"model": ErrorResponse, "description": "Document not found"},
        500: {"model": ErrorResponse, "description": "Graph index request failed"},
    },
    summary="Trigger Graph Indexing for a Document",
    description="Extracts entities and relationships from document chunks and indexes them in Neo4j in the background.",
)
async def index_document_graph(
    document_id: str,
    background_tasks: BackgroundTasks,
    doc_repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
) -> GraphIndexReceipt:
    document = await doc_repo.get_by_id(document_id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    next_version = document.graph_version + 1

    # Queue graph indexing in the background
    background_tasks.add_task(run_background_graph_indexing, document_id, next_version)

    return GraphIndexReceipt(
        document_id=document_id,
        status="processing",
        message="Graph indexing task submitted successfully and is executing in the background.",
        graph_version=next_version,
    )


@router.post(
    "/graph/search",
    response_model=GraphSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Query Knowledge Graph",
    description="Performs Cypher-backed entity and relationship neighborhood retrieval.",
)
async def search_graph(
    payload: GraphSearchRequest,
    query_service: GraphQueryService = Depends(get_graph_query_service),
    doc_repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
    graph_repo: Neo4jGraphRepository = Depends(get_graph_repository),
) -> GraphSearchResponse:
    try:
        # We query the Neo4j Graph directly
        # To get the raw matching entities and their relationships, let's call the repository's direct search method
        # and format it matching the response schema.
        raw_results = await graph_repo.search(payload.query, payload.limit)

        results = [
            GraphSearchResultItem(
                entity_name=r.entity_name,
                entity_type=r.entity_type,
                related_entities=r.related_entities,
                relationships=r.relationships,
                score=r.score,
            )
            for r in raw_results
        ]

        if not results:
            results = await _local_graph_results(
                payload.query, doc_repo, payload.limit
            )

        return GraphSearchResponse(query=payload.query, results=results)
    except Exception as e:
        logger.error(f"Graph search endpoint failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Graph search failed: {str(e)}",
        )


@router.delete(
    "/graph/document/{document_id}",
    response_model=GraphDeleteResponse,
    status_code=status.HTTP_200_OK,
    responses={500: {"model": ErrorResponse, "description": "Graph deletion failed"}},
    summary="Delete Graph Elements for a Document",
    description="Permanently deletes all entity relationships and orphaned nodes linked to the document in Neo4j.",
)
async def delete_document_graph(
    document_id: str,
    graph_repo: Neo4jGraphRepository = Depends(get_graph_repository),
) -> GraphDeleteResponse:
    try:
        await graph_repo.delete_document_graph(document_id)
        return GraphDeleteResponse(
            document_id=document_id,
            success=True,
            message=f"All graph elements associated with document '{document_id}' have been successfully wiped from Neo4j.",
        )
    except Exception as e:
        logger.error(f"Graph delete endpoint failed for document {document_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to wipe graph elements: {str(e)}",
        )


@router.get(
    "/graph/statistics",
    response_model=GraphStatisticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Graph Database Statistics",
    description="Returns global statistics about node count, relationship edge count, and entity type counts.",
)
async def get_graph_statistics(
    query_service: GraphQueryService = Depends(get_graph_query_service),
    doc_repo: SQLAlchemyDocumentRepository = Depends(get_document_repository),
) -> GraphStatisticsResponse:
    try:
        stats = await query_service.get_statistics()
        if not stats.get("node_count"):
            stats = await _local_graph_statistics(doc_repo)
        return GraphStatisticsResponse(
            node_count=stats.get("node_count", 0),
            edge_count=stats.get("edge_count", 0),
            entity_type_distribution=stats.get("entity_type_distribution", {}),
        )
    except Exception as e:
        logger.error(f"Graph statistics endpoint failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve graph statistics: {str(e)}",
        )
