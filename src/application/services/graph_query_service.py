import logging
from typing import Any, Dict, List, Optional, Set

from src.domain.entities import GraphSearchResult
from src.domain.repositories.document_repository import DocumentRepository
from src.domain.repositories.graph_repository import GraphRepository

logger = logging.getLogger("chronos.application.graph_query_service")


class GraphQueryService:
    """
    Application Service managing graph-based querying.
    Retrieves entity-relationship context from Neo4j, fetches the original
    document chunks from SQLite, and normalizes them into standard RAG search hits.
    """

    def __init__(
        self,
        document_repository: DocumentRepository,
        graph_repository: GraphRepository,
    ) -> None:
        self._doc_repo = document_repository
        self._graph_repo = graph_repository

    async def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Query Neo4j graph, retrieve referenced source chunks, and return
        as list of normalized chunk dicts sorted by relevance.
        """
        logger.info(f"Graph query search: '{query}' with limit={limit}")
        try:
            graph_results: List[GraphSearchResult] = await self._graph_repo.search(query, limit)
            return await self._normalize_graph_results(graph_results, limit)
        except Exception as e:
            logger.error(f"Graph query search failed: {e}")
            return []

    async def get_entity_context(self, entity_name: str, depth: int = 2) -> List[Dict[str, Any]]:
        """
        Return the context sub-graph neighborhood around a specific entity.
        """
        logger.info(f"Graph context request: '{entity_name}' with depth={depth}")
        try:
            graph_results: List[GraphSearchResult] = await self._graph_repo.get_entity_context(
                entity_name, depth
            )
            return await self._normalize_graph_results(graph_results, limit=20)
        except Exception as e:
            logger.error(f"Graph entity context retrieval failed: {e}")
            return []

    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get global graph database statistics.
        """
        return await self._graph_repo.get_statistics()

    async def _normalize_graph_results(
        self, graph_results: List[GraphSearchResult], limit: int
    ) -> List[Dict[str, Any]]:
        """
        Map GraphSearchResult source chunk IDs to their complete SQLite text chunk entities
        and format them to match the HybridSearch search hit dictionary shape.
        """
        normalized_hits: List[Dict[str, Any]] = []
        seen_chunk_ids: Set[str] = set()
        doc_cache: Dict[str, Any] = {}

        for res in graph_results:
            score = res.score if res.score > 0 else 1.0

            for chunk_id in res.source_chunk_ids:
                if not chunk_id or chunk_id in seen_chunk_ids:
                    continue

                seen_chunk_ids.add(chunk_id)

                try:
                    # Fetch text chunk
                    chunk = await self._doc_repo.get_chunk_by_id(chunk_id)
                    if not chunk:
                        continue

                    # Fetch parent document for filename/file_type
                    doc_id = chunk.document_id
                    if doc_id not in doc_cache:
                        doc = await self._doc_repo.get_by_id(doc_id)
                        doc_cache[doc_id] = doc

                    doc = doc_cache[doc_id]
                    filename = doc.filename if doc else "Unknown"
                    file_type = doc.file_type.value if doc else "txt"

                    normalized_hits.append({
                        "chunk_id": chunk.id,
                        "document_id": doc_id,
                        "score": score,
                        "text": chunk.text,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                        "word_count": chunk.word_count,
                        "filename": filename,
                        "file_type": file_type,
                        "dense_score": score,
                        "bm25_score": 0.0,
                        "rerank_score": score,
                    })
                except Exception as ex:
                    logger.warning(f"Failed to normalize source chunk {chunk_id}: {ex}")
                    continue

        # Sort by score descending and truncate to limit
        normalized_hits.sort(key=lambda x: x["score"], reverse=True)
        return normalized_hits[:limit]
