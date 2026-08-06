"""
Document Service — Application Layer

Handles CRUD business operations for documents.
Separated from IngestionService to keep responsibilities focused:
  - IngestionService  → pipeline (parse, chunk, persist)
  - DocumentService   → lifecycle management (list, retrieve, delete)
"""

import logging

from src.core.exceptions import EntityNotFoundException
from src.domain.entities import Document, DocumentChunk
from src.domain.repositories.document_repository import DocumentRepository

logger = logging.getLogger("chronos.application.document_service")


class DocumentService:
    """
    Business operations for document lifecycle management.

    Enforces domain rules (e.g. 404 when document not found)
    and delegates all persistence to the injected repository.
    """

    def __init__(self, document_repository: DocumentRepository) -> None:
        self._repo = document_repository

    async def get_document(self, document_id: str) -> Document:
        """
        Retrieve a single document by ID.
        Raises EntityNotFoundException if not found.
        """
        document = await self._repo.get_by_id(document_id)
        if not document:
            raise EntityNotFoundException(
                f"Document with ID '{document_id}' was not found."
            )
        logger.debug(f"Retrieved document: {document_id}")
        return document

    async def list_documents(
        self,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Document]:
        """
        List all documents with optional pagination.
        Applies sensible defaults: skip=0, limit=50.
        """
        documents = await self._repo.list_all(skip=skip, limit=limit)
        logger.debug(f"Listed {len(documents)} documents (skip={skip}, limit={limit})")
        return documents

    async def delete_document(self, document_id: str) -> None:
        """
        Delete a document and all its associated chunks.
        Raises EntityNotFoundException if the document does not exist.
        """
        deleted = await self._repo.delete(document_id)
        if not deleted:
            raise EntityNotFoundException(
                f"Document with ID '{document_id}' was not found."
            )
        logger.info(f"Deleted document: {document_id}")

    async def get_document_chunks(self, document_id: str) -> list[DocumentChunk]:
        """
        Retrieve all text chunks for a document.
        First validates the document exists, then returns its chunks.
        """
        # Validate document existence
        await self.get_document(document_id)
        chunks = await self._repo.get_chunks(document_id)
        logger.debug(f"Retrieved {len(chunks)} chunks for document: {document_id}")
        return chunks

    async def get_total_count(self) -> int:
        """Return the total number of documents in the system."""
        return await self._repo.count()
