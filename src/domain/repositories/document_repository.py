from abc import ABC, abstractmethod

from src.domain.entities import Document, DocumentChunk


class DocumentRepository(ABC):
    """
    Abstract interface defining all persistence operations for
    Document and DocumentChunk domain entities.

    Following the Dependency Inversion Principle, the application layer
    depends on this abstraction — never on the concrete SQLAlchemy implementation.
    Swapping storage backends (SQLite → PostgreSQL → any DB) requires zero
    changes outside the infrastructure layer.
    """

    @abstractmethod
    async def save(self, document: Document) -> Document:
        """Persist a new document record. Returns the saved entity."""
        pass

    @abstractmethod
    async def update(self, document: Document) -> Document:
        """Update an existing document record (e.g., status, chunk count)."""
        pass

    @abstractmethod
    async def get_by_id(self, document_id: str) -> Document | None:
        """Retrieve a single document by its unique ID."""
        pass

    @abstractmethod
    async def list_all(self, skip: int = 0, limit: int = 100) -> list[Document]:
        """List all documents with optional pagination."""
        pass

    @abstractmethod
    async def delete(self, document_id: str) -> bool:
        """
        Permanently delete a document and all its chunks.
        Returns True if deleted, False if document was not found.
        """
        pass

    @abstractmethod
    async def save_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        """Bulk persist a list of document chunks."""
        pass

    @abstractmethod
    async def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        """Retrieve all chunks belonging to a given document."""
        pass

    @abstractmethod
    async def get_chunk_by_id(self, chunk_id: str) -> DocumentChunk | None:
        """Retrieve a single text chunk by its unique ID."""
        pass

    @abstractmethod
    async def count(self) -> int:
        """Return the total number of documents in the repository."""
        pass

