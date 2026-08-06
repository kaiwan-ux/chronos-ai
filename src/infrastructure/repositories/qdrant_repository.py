import logging
import time
from typing import Any, Dict, List, Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as rest_models

from src.core.config import settings
from src.core.metrics import (
    QDRANT_OPERATIONS_TOTAL,
    QDRANT_SEARCH_LATENCY_SECONDS,
    QDRANT_UPSERT_LATENCY_SECONDS,
)
from src.domain.repositories.vector_repository import VectorRepository

logger = logging.getLogger("chronos.infrastructure.qdrant")


class QdrantVectorRepository(VectorRepository):
    """
    Concrete implementation of VectorRepository backed by Qdrant.
    Handles connections, schema creations, vectors insert, and similarity search queries.
    """

    def __init__(self) -> None:
        self._client: Optional[AsyncQdrantClient] = None
        self._collection_name = settings.QDRANT_COLLECTION

    async def initialize(self) -> None:
        """
        Create the AsyncQdrantClient connection and ensure the vector collection
        exists with 768 dimensions (for BGE-base embeddings) using Cosine distance.
        """
        if self._client is not None:
            return

        # Use in-memory fallback during unit/integration tests to eliminate local Docker dependency
        if settings.APP_ENV == "testing":
            logger.info("Initializing in-memory Qdrant client for testing")
            self._client = AsyncQdrantClient(location=":memory:")
            await self._ensure_collection()
            return

        logger.info(f"Connecting to Qdrant instance at: {settings.QDRANT_URL}")
        try:
            self._client = AsyncQdrantClient(url=settings.QDRANT_URL)
            await self._ensure_collection()
            logger.info("Connected to Qdrant instance successfully.")
        except Exception as err:
            logger.warning(
                f"Qdrant connection to {settings.QDRANT_URL} failed: {err}. "
                "Falling back to in-memory Qdrant client for degraded mode."
            )
            self._client = AsyncQdrantClient(location=":memory:")
            await self._ensure_collection()

    async def _ensure_collection(self) -> None:
        """Helper to ensure the target collection exists."""
        if self._client is None:
            return
        exists = await self._client.collection_exists(self._collection_name)
        if not exists:
            logger.info(
                f"Creating Qdrant collection '{self._collection_name}' "
                "with dim=768 (Cosine metric)"
            )
            await self._client.create_collection(
                collection_name=self._collection_name,
                vectors_config=rest_models.VectorParams(
                    size=768,
                    distance=rest_models.Distance.COSINE,
                ),
            )

    async def upsert_chunks(
        self,
        document_id: str,
        chunks: List[Dict[str, Any]],
    ) -> None:
        """
        Upsert a list of document chunks and their BGE-base embeddings.
        """
        await self.initialize()

        points = []
        for chunk in chunks:
            points.append(
                rest_models.PointStruct(
                    id=chunk["id"],
                    vector=chunk["vector"],
                    payload={
                        "document_id": document_id,
                        "text": chunk["text"],
                        "page_number": chunk["page_number"],
                        "chunk_index": chunk["chunk_index"],
                        "word_count": chunk["word_count"],
                        "filename": chunk["filename"],
                        "file_type": chunk["file_type"],
                    },
                )
            )

        if points:
            start = time.perf_counter()
            try:
                await self._client.upsert(
                    collection_name=self._collection_name,
                    points=points,
                )
                QDRANT_UPSERT_LATENCY_SECONDS.observe(time.perf_counter() - start)
                QDRANT_OPERATIONS_TOTAL.labels(operation="upsert", status="success").inc()
            except Exception:
                QDRANT_OPERATIONS_TOTAL.labels(operation="upsert", status="error").inc()
                raise
            logger.debug(
                f"Upserted {len(points)} vector points for document: {document_id}"
            )

    async def search_similar(
        self,
        vector: List[float],
        limit: int = 50,
        filter_document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Similarity search using query_points (qdrant-client >= 1.7).
        The legacy .search() method was removed in v1.7+.
        """
        await self.initialize()

        # Build payload filter if document ID is specified
        query_filter = None
        if filter_document_id:
            query_filter = rest_models.Filter(
                must=[
                    rest_models.FieldCondition(
                        key="document_id",
                        match=rest_models.MatchValue(value=filter_document_id),
                    )
                ]
            )

        # query_points returns a QueryResponse with a .points attribute
        start = time.perf_counter()
        try:
            response = await self._client.query_points(
                collection_name=self._collection_name,
                query=vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
            QDRANT_SEARCH_LATENCY_SECONDS.observe(time.perf_counter() - start)
            QDRANT_OPERATIONS_TOTAL.labels(operation="search", status="success").inc()
        except Exception:
            QDRANT_OPERATIONS_TOTAL.labels(operation="search", status="error").inc()
            raise

        hits = []
        for hit in response.points:
            payload = hit.payload or {}
            hits.append(
                {
                    "chunk_id": str(hit.id),
                    "document_id": payload.get("document_id"),
                    "score": hit.score,
                    "text": payload.get("text", ""),
                    "page_number": payload.get("page_number", 1),
                    "chunk_index": payload.get("chunk_index", 0),
                    "word_count": payload.get("word_count", 0),
                    "filename": payload.get("filename", ""),
                    "file_type": payload.get("file_type", ""),
                }
            )
        return hits

    async def delete_document_vectors(self, document_id: str) -> None:
        """
        Clears all vector points matching the given document ID.
        """
        await self.initialize()

        await self._client.delete(
            collection_name=self._collection_name,
            points_selector=rest_models.FilterSelector(
                filter=rest_models.Filter(
                    must=[
                        rest_models.FieldCondition(
                            key="document_id",
                            match=rest_models.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
        )
        logger.info(f"Cleared vector indexes in Qdrant for document: {document_id}")

    async def close(self) -> None:
        """
        Safely disposes the underlying Qdrant client connection channel.
        """
        if self._client is not None:
            try:
                await self._client.close()
            except Exception:
                pass
            self._client = None
