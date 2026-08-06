import logging
from typing import Any, Dict, List, Optional

from src.domain.repositories.vector_repository import VectorRepository

logger = logging.getLogger("chronos.application.vector")


class VectorService:
    """
    Application-level service managing vector indexing and retrieval operations.
    Relies on Domain VectorRepository interface.
    """

    def __init__(self, vector_repository: VectorRepository) -> None:
        self._repo = vector_repository

    async def initialize(self) -> None:
        """Ensure vector repository is initialized."""
        await self._repo.initialize()

    async def index_chunks(
        self,
        document_id: str,
        chunks: List[Dict[str, Any]],
    ) -> None:
        """
        Send document chunks with vectors to the repository.
        """
        await self._repo.upsert_chunks(document_id, chunks)

    async def search(
        self,
        vector: List[float],
        limit: int = 50,
        filter_document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform dense vector similarity search.
        """
        return await self._repo.search_similar(
            vector=vector,
            limit=limit,
            filter_document_id=filter_document_id,
        )

    async def delete_document_vectors(self, document_id: str) -> None:
        """
        Remove all indexed vectors matching a document ID.
        """
        await self._repo.delete_document_vectors(document_id)
