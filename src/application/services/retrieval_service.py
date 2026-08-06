import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

from src.application.services.bm25_service import BM25Service
from src.application.services.document_service import DocumentService
from src.application.services.embedding_service import EmbeddingService
from src.application.services.hybrid_service import HybridService
from src.application.services.reranker_service import RerankerService
from src.application.services.vector_service import VectorService
from src.core.exceptions import ApplicationException, EntityNotFoundException
from src.core.metrics import (
    BM25_LATENCY_SECONDS,
    RETRIEVAL_LATENCY_SECONDS,
    RETRIEVAL_RESULTS_COUNT,
)

logger = logging.getLogger("chronos.application.retrieval")


class RetrievalService:
    """
    Facade orchestrator coordinating the Phase 3 retrieval engine.
    Wires together embedding generation, vector lookup, lexical BM25 indexing,
    hybrid fusion, and reranking.
    """

    def __init__(
        self,
        document_service: DocumentService,
        embedding_service: EmbeddingService,
        vector_service: VectorService,
        bm25_service: BM25Service,
        hybrid_service: HybridService,
        reranker_service: RerankerService,
    ) -> None:
        self._doc_service = document_service
        self._embed_service = embedding_service
        self._vector_service = vector_service
        self._bm25_service = bm25_service
        self._hybrid_service = hybrid_service
        self._reranker_service = reranker_service

    async def initialize(self) -> None:
        """Initialize connection endpoints (e.g. Qdrant connection)."""
        await self._vector_service.initialize()

    async def index_document(self, document_id: str) -> int:
        """
        Retrieves a processed document from SQLite database, generates dense
        vectors for all its text chunks, and persists them into the vector store.
        Returns the total number of chunks indexed.
        """
        logger.info(f"Indexing document: {document_id}")

        # 1. Fetch document and chunks from SQLite repository
        document = await self._doc_service.get_document(document_id)
        if document.status.value != "ready":
            raise ApplicationException(
                f"Document '{document_id}' cannot be indexed. "
                f"Current status: {document.status.value} (must be 'ready')."
            )

        chunks = await self._doc_service.get_document_chunks(document_id)
        if not chunks:
            logger.warning(f"Document '{document_id}' has no chunks to index.")
            return 0

        # 2. Extract texts and generate BGE-base embeddings
        texts = [chunk.text for chunk in chunks]
        # SentenceTransformer inference is synchronous and CPU/GPU intensive.
        # Keep it off the FastAPI event loop so chat and page requests stay responsive.
        vectors = await asyncio.to_thread(self._embed_service.embed_documents, texts)

        # 3. Format chunks with vectors for upsert
        vector_payloads = []
        for idx, chunk in enumerate(chunks):
            vector_payloads.append(
                {
                    "id": chunk.id,
                    "vector": vectors[idx],
                    "text": chunk.text,
                    "page_number": chunk.page_number,
                    "chunk_index": chunk.chunk_index,
                    "word_count": chunk.word_count,
                    "filename": document.filename,
                    "file_type": document.file_type.value,
                }
            )

        # 4. Persistence upsert
        await self._vector_service.index_chunks(document_id, vector_payloads)
        logger.info(f"Successfully indexed {len(chunks)} chunks for document {document_id}")
        return len(chunks)

    async def search(
        self,
        query: str,
        limit: int = 10,
        filter_document_id: Optional[str] = None,
        dense_weight: float = 0.7,
        keyword_weight: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """
        Executes a hybrid similarity search pipeline with parallel processing:
          1. Dense similarity search in Qdrant (top 50) - in parallel
          2. Lexical keyword BM25 search in SQLite chunks (top 50) - in parallel  
          3. MinMax scaling score fusion
          4. Cross-Encoder reranking
          5. Returns top results up to limit
        """
        logger.info(
            f"Query search: '{query}'",
            extra={
                "limit": limit,
                "filter_doc": filter_document_id,
                "dense_w": dense_weight,
                "keyword_w": keyword_weight,
            },
        )

        if not query.strip():
            raise ApplicationException("Query string cannot be empty.")

        _retrieval_start = time.perf_counter()
        _strategy_label = "hybrid"

        # Get document chunks for BM25
        if filter_document_id:
            db_chunks = await self._doc_service.get_document_chunks(
                filter_document_id
            )
        else:
            docs = await self._doc_service.list_documents(limit=1000)
            ready_docs = [doc for doc in docs if doc.status.value == "ready"]
            if not ready_docs:
                logger.info("Retrieval skipped because no ready documents exist.")
                return []
            db_chunks = []
            for doc in ready_docs:
                db_chunks.extend(
                    await self._doc_service.get_document_chunks(doc.id)
                )

        # --- Pipeline Stages 1 & 2: Parallel Dense + Lexical Retrieval ---
        # Run embedding generation and BM25 search in parallel
        async def dense_search_task():
            query_vector = await asyncio.to_thread(self._embed_service.embed_query, query)
            return await self._vector_service.search(
                vector=query_vector,
                limit=50,
                filter_document_id=filter_document_id,
            )

        async def lexical_search_task():
            _bm25_start = time.perf_counter()
            results = await asyncio.to_thread(
                self._bm25_service.search,
                query,
                db_chunks,
                50,
            )
            BM25_LATENCY_SECONDS.observe(time.perf_counter() - _bm25_start)
            return results

        # Execute both searches in parallel
        dense_hits, lexical_hits = await asyncio.gather(
            dense_search_task(),
            lexical_search_task(),
        )

        # --- Pipeline Stage 3: Score Fusion ---
        fused_hits = self._hybrid_service.fuse_results(
            dense_results=dense_hits,
            lexical_results=lexical_hits,
            dense_weight=dense_weight,
            keyword_weight=keyword_weight,
        )

        # --- Pipeline Stage 4: Cross-Encoder Reranking ---
        # Rerank the top fused candidates using async thread
        final_results = await asyncio.to_thread(
            self._reranker_service.rerank,
            query,
            fused_hits,
            limit,
        )

        _total_latency = time.perf_counter() - _retrieval_start
        RETRIEVAL_LATENCY_SECONDS.labels(strategy=_strategy_label).observe(_total_latency)
        RETRIEVAL_RESULTS_COUNT.labels(strategy=_strategy_label).observe(len(final_results))

        logger.info(f"Retrieval complete in {_total_latency:.2f}s. Found {len(final_results)} items.")
        return final_results

    async def delete_document_index(self, document_id: str) -> None:
        """
        Removes all indexed vectors associated with the document from Qdrant.
        Raises EntityNotFoundException if document record does not exist in SQLite.
        """
        logger.info(f"Deleting document index: {document_id}")
        # Verify document exists in relational store first
        await self._doc_service.get_document(document_id)
        await self._vector_service.delete_document_vectors(document_id)

    async def reindex_document(self, document_id: str) -> int:
        """
        Wipes existing vectors for the document and regenerates index.
        """
        logger.info(f"Reindexing document: {document_id}")
        await self.delete_document_index(document_id)
        return await self.index_document(document_id)
