"""
Unit Tests — Document Service

Tests the DocumentService CRUD operations with a mock repository.
Verifies business rules like 404 raising and pagination pass-through.
"""

import pytest

from src.application.services.document_service import DocumentService
from src.core.exceptions import EntityNotFoundException
from src.domain.entities import (
    Document,
    DocumentChunk,
    DocumentStatus,
    SupportedFileType,
)
from src.domain.repositories.document_repository import DocumentRepository


class MockDocumentRepository(DocumentRepository):
    def __init__(self) -> None:
        self._documents: dict[str, Document] = {}
        self._chunks: dict[str, list[DocumentChunk]] = {}

    async def save(self, document: Document) -> Document:
        self._documents[document.id] = document
        return document

    async def update(self, document: Document) -> Document:
        self._documents[document.id] = document
        return document

    async def get_by_id(self, document_id: str) -> Document | None:
        return self._documents.get(document_id)

    async def list_all(self, skip: int = 0, limit: int = 100) -> list[Document]:
        docs = list(self._documents.values())
        return docs[skip : skip + limit]

    async def delete(self, document_id: str) -> bool:
        if document_id not in self._documents:
            return False
        del self._documents[document_id]
        self._chunks.pop(document_id, None)
        return True

    async def save_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        if chunks:
            doc_id = chunks[0].document_id
            self._chunks.setdefault(doc_id, []).extend(chunks)
        return chunks

    async def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        return self._chunks.get(document_id, [])

    async def get_chunk_by_id(self, chunk_id: str) -> DocumentChunk | None:
        for chunks in self._chunks.values():
            for chunk in chunks:
                if chunk.id == chunk_id:
                    return chunk
        return None

    async def count(self) -> int:
        return len(self._documents)


def make_document(filename: str = "test.pdf") -> Document:
    return Document(
        filename=filename,
        file_type=SupportedFileType.PDF,
        file_size_bytes=1024,
        status=DocumentStatus.READY,
        total_chunks=5,
        total_pages=2,
        total_words=200,
    )


@pytest.mark.anyio
async def test_get_document_returns_existing():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    doc = make_document()
    await repo.save(doc)

    result = await service.get_document(doc.id)
    assert result.id == doc.id
    assert result.filename == "test.pdf"


@pytest.mark.anyio
async def test_get_document_raises_not_found():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    with pytest.raises(EntityNotFoundException, match="not found"):
        await service.get_document("nonexistent-id")


@pytest.mark.anyio
async def test_list_documents_returns_all():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    for i in range(3):
        await repo.save(make_document(f"file_{i}.txt"))

    results = await service.list_documents()
    assert len(results) == 3


@pytest.mark.anyio
async def test_list_documents_pagination():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    for i in range(5):
        await repo.save(make_document(f"file_{i}.txt"))

    page1 = await service.list_documents(skip=0, limit=2)
    page2 = await service.list_documents(skip=2, limit=2)

    assert len(page1) == 2
    assert len(page2) == 2
    assert {d.id for d in page1}.isdisjoint({d.id for d in page2})


@pytest.mark.anyio
async def test_delete_document_removes_record():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    doc = make_document()
    await repo.save(doc)

    await service.delete_document(doc.id)

    result = await repo.get_by_id(doc.id)
    assert result is None


@pytest.mark.anyio
async def test_delete_document_raises_not_found():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    with pytest.raises(EntityNotFoundException):
        await service.delete_document("ghost-id")


@pytest.mark.anyio
async def test_get_document_chunks_returns_chunks():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    doc = make_document()
    await repo.save(doc)
    chunk = DocumentChunk(
        document_id=doc.id,
        chunk_index=0,
        text="Sample chunk text",
        page_number=1,
        word_count=3,
    )
    await repo.save_chunks([chunk])

    chunks = await service.get_document_chunks(doc.id)
    assert len(chunks) == 1
    assert chunks[0].text == "Sample chunk text"


@pytest.mark.anyio
async def test_get_total_count():
    repo = MockDocumentRepository()
    service = DocumentService(document_repository=repo)

    for i in range(4):
        await repo.save(make_document(f"f{i}.txt"))

    count = await service.get_total_count()
    assert count == 4
