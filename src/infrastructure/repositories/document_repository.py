"""
SQLAlchemy Document Repository — Infrastructure Layer

Concrete implementation of the domain's DocumentRepository interface.
All persistence logic lives here — the application layer never touches
SQLAlchemy, raw SQL, or ORM models directly.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities import (
    Document,
    DocumentChunk,
    DocumentStatus,
    SupportedFileType,
)
from src.domain.repositories.document_repository import DocumentRepository
from src.infrastructure.models import DocumentChunkModel, DocumentModel

logger = logging.getLogger("chronos.infrastructure.repositories.document")


def _model_to_domain(model: DocumentModel) -> Document:
    """Map a DocumentModel ORM instance to a pure Document domain entity."""
    return Document(
        id=model.id,
        filename=model.filename,
        file_type=SupportedFileType(model.file_type),
        file_size_bytes=model.file_size_bytes,
        status=DocumentStatus(model.status),
        total_chunks=model.total_chunks,
        total_pages=model.total_pages,
        total_words=model.total_words,
        error_message=model.error_message,
        graph_version=model.graph_version,
        graph_indexed_at=model.graph_indexed_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _chunk_model_to_domain(model: DocumentChunkModel) -> DocumentChunk:
    """Map a DocumentChunkModel ORM instance to a DocumentChunk domain entity."""
    return DocumentChunk(
        id=model.id,
        document_id=model.document_id,
        chunk_index=model.chunk_index,
        text=model.text,
        page_number=model.page_number,
        word_count=model.word_count,
        created_at=model.created_at,
    )


class SQLAlchemyDocumentRepository(DocumentRepository):
    """
    Async SQLAlchemy 2.0 implementation of DocumentRepository.
    Accepts an AsyncSession injected per-request via FastAPI Depends().
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, document: Document) -> Document:
        """Insert a new document record into the database."""
        model = DocumentModel(
            id=document.id,
            filename=document.filename,
            file_type=document.file_type.value,
            file_size_bytes=document.file_size_bytes,
            status=document.status.value,
            total_chunks=document.total_chunks,
            total_pages=document.total_pages,
            total_words=document.total_words,
            error_message=document.error_message,
            graph_version=document.graph_version,
            graph_indexed_at=document.graph_indexed_at,
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
        self._session.add(model)
        await self._session.flush()  # Write to DB without committing
        logger.debug(f"Saved document record: {document.id}")
        return document

    async def update(self, document: Document) -> Document:
        """Update an existing document's mutable fields."""
        result = await self._session.get(DocumentModel, document.id)
        if not result:
            raise ValueError(f"Document {document.id} not found for update")

        result.status = document.status.value
        result.total_chunks = document.total_chunks
        result.total_pages = document.total_pages
        result.total_words = document.total_words
        result.error_message = document.error_message
        result.graph_version = document.graph_version
        result.graph_indexed_at = document.graph_indexed_at
        result.updated_at = datetime.now(UTC)

        await self._session.flush()
        logger.debug(
            f"Updated document: {document.id} → status={document.status.value}"
        )
        return document

    async def get_by_id(self, document_id: str) -> Document | None:
        """Fetch a single document by primary key."""
        model = await self._session.get(DocumentModel, document_id)
        if not model:
            return None
        return _model_to_domain(model)

    async def list_all(self, skip: int = 0, limit: int = 100) -> list[Document]:
        """Paginated list of all documents ordered by creation date."""
        stmt = (
            select(DocumentModel)
            .order_by(DocumentModel.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [_model_to_domain(m) for m in models]

    async def delete(self, document_id: str) -> bool:
        """
        Delete a document and all its chunks (cascade enforced at DB level).
        Returns False if document does not exist.
        """
        model = await self._session.get(DocumentModel, document_id)
        if not model:
            logger.debug(f"Delete attempted on non-existent document: {document_id}")
            return False

        await self._session.delete(model)
        await self._session.flush()
        logger.info(f"Deleted document: {document_id}")
        return True

    async def save_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        """Bulk-insert a list of DocumentChunk entities."""
        models = [
            DocumentChunkModel(
                id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                page_number=chunk.page_number,
                word_count=chunk.word_count,
                created_at=chunk.created_at,
            )
            for chunk in chunks
        ]
        self._session.add_all(models)
        await self._session.flush()
        logger.debug(
            f"Saved {len(chunks)} chunks for document {chunks[0].document_id if chunks else 'N/A'}"
        )
        return chunks

    async def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        """Retrieve all chunks for a document, ordered by chunk index."""
        stmt = (
            select(DocumentChunkModel)
            .where(DocumentChunkModel.document_id == document_id)
            .order_by(DocumentChunkModel.chunk_index)
        )
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [_chunk_model_to_domain(m) for m in models]

    async def get_chunk_by_id(self, chunk_id: str) -> DocumentChunk | None:
        """Retrieve a single text chunk by its unique ID."""
        model = await self._session.get(DocumentChunkModel, chunk_id)
        if not model:
            return None
        return _chunk_model_to_domain(model)

    async def count(self) -> int:
        """Return total document count."""
        stmt = select(func.count()).select_from(DocumentModel)
        result = await self._session.execute(stmt)
        return result.scalar_one()

