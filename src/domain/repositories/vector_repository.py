from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class VectorRepository(ABC):
    """
    Abstract Base Class defining required operations for managing,
    indexing, and searching dense vector embeddings.
    """

    @abstractmethod
    async def initialize(self) -> None:
        """
        Pre-flight check: establishes connections and ensures the target
        vector collection exists with correct indexing properties.
        """
        pass

    @abstractmethod
    async def upsert_chunks(
        self,
        document_id: str,
        chunks: List[Dict[str, Any]],
    ) -> None:
        """
        Persists a list of document chunks and their associated dense vectors.
        Each chunk dictionary should contain:
          - "id": unique chunk UUID (str)
          - "vector": dense vector embedding (List[float])
          - "text": raw chunk text (str)
          - "page_number": source page (int)
          - "chunk_index": position index (int)
          - "word_count": text word count (int)
          - "filename": source filename (str)
          - "file_type": extension type (str)
        """
        pass

    @abstractmethod
    async def search_similar(
        self,
        vector: List[float],
        limit: int = 50,
        filter_document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Performs a dense vector similarity search (cosine distance).
        Returns a list of search hits, each formatted as a dictionary containing:
          - "chunk_id": chunk UUID (str)
          - "document_id": parent document UUID (str)
          - "score": similarity score (float)
          - "text": chunk text content (str)
          - "page_number": source page (int)
          - "chunk_index": position index (int)
          - "word_count": word count (int)
          - "filename": source filename (str)
          - "file_type": source file type (str)
        """
        pass

    @abstractmethod
    async def delete_document_vectors(self, document_id: str) -> None:
        """
        Deletes all indexed vectors associated with the given document ID.
        """
        pass

    @abstractmethod
    async def close(self) -> None:
        """
        Safely shuts down connection channels to the vector database.
        """
        pass
