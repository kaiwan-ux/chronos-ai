import logging
from typing import Any, Dict, List, Optional
from src.application.services.retrieval_service import RetrievalService
from src.application.services.memory_service import MemoryService
from src.domain.entities import Citation, Message

logger = logging.getLogger("chronos.application.tool_services")


class DocumentSearchTool:
    """
    Decoupled tool service for executing document hybrid search.
    Can be reused by agents, workflows, or MCP tool layers.
    """

    def __init__(self, retrieval_service: RetrievalService) -> None:
        self._retrieval_service = retrieval_service

    async def run(
        self,
        query: str,
        limit: int = 5,
        filter_document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Query the hybrid search engine (BGE Cosine + BM25 + CrossEncoder).
        Returns raw chunk dicts with scores.
        """
        logger.info(f"Executing DocumentSearchTool with query='{query}' limit={limit}")
        return await self._retrieval_service.search(
            query=query,
            limit=limit,
            filter_document_id=filter_document_id,
        )


class HistoryLookupTool:
    """
    Decoupled tool service for retrieving conversation history.
    """

    def __init__(self, memory_service: MemoryService) -> None:
        self._memory_service = memory_service

    async def run(self, conversation_id: str) -> List[Message]:
        """
        Fetch conversation message logs from SQLite memory.
        """
        logger.info(f"Executing HistoryLookupTool for conversation='{conversation_id}'")
        return await self._memory_service.get_conversation_history(conversation_id)


class CitationLookupTool:
    """
    Decoupled tool service for resolving and formatting citations.
    """

    def run(self, chunks: List[Dict[str, Any]]) -> List[Citation]:
        """
        Map search result chunks to domain Citation entities.
        """
        logger.info(f"Executing CitationLookupTool on {len(chunks)} chunks")
        citations = []
        for c in chunks:
            citations.append(
                Citation(
                    document_id=c.get("document_id", ""),
                    filename=c.get("filename", "Unknown"),
                    page_number=c.get("page_number", 1),
                    text=c.get("text", ""),
                    score=c.get("rerank_score") or c.get("score") or 0.0,
                )
            )
        return citations


class GraphSearchTool:
    """
    Decoupled tool service for executing Neo4j knowledge graph searches.
    Can be reused by LangGraph nodes or other orchestration layers.
    """

    def __init__(self, graph_query_service: Any) -> None:
        self._graph_query_service = graph_query_service

    async def run(
        self,
        query: str,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Query the Neo4j Knowledge Graph search service.
        Returns standard chunk dicts mapped from graph nodes.
        """
        logger.info(f"Executing GraphSearchTool with query='{query}' limit={limit}")
        if self._graph_query_service is None:
            logger.warning("Graph search tool run called but no graph query service configured.")
            return []
        return await self._graph_query_service.search(query=query, limit=limit)

