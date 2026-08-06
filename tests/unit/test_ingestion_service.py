"""
Unit Tests — Ingestion Service

Tests the ingestion pipeline components in complete isolation:
- Loader factory selection
- Text cleaning
- Chunking logic
- Full pipeline with mock repository
"""

import pytest

from src.application.services.ingestion_service import (
    IngestionService,
    chunk_text,
    clean_text,
    get_loader,
)
from src.core.exceptions import ApplicationException
from src.domain.entities import (
    Document,
    DocumentChunk,
    DocumentStatus,
    SupportedFileType,
)
from src.domain.repositories.document_repository import DocumentRepository

# ─────────────────────────────────────────────────────────────────────────────
# In-Memory Mock Repository (test double for SQLAlchemy)
# ─────────────────────────────────────────────────────────────────────────────


class MockDocumentRepository(DocumentRepository):
    """
    Pure in-memory implementation of DocumentRepository.
    Used exclusively in unit tests to avoid DB dependencies.
    """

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


# ─────────────────────────────────────────────────────────────────────────────
# Loader Factory Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_loader_factory_returns_pdf_loader():
    loader = get_loader(SupportedFileType.PDF)
    assert callable(loader)


def test_loader_factory_returns_docx_loader():
    loader = get_loader(SupportedFileType.DOCX)
    assert callable(loader)


def test_loader_factory_returns_txt_loader():
    loader = get_loader(SupportedFileType.TXT)
    assert callable(loader)


def test_loader_factory_returns_md_loader():
    loader = get_loader(SupportedFileType.MARKDOWN)
    assert callable(loader)


def test_txt_loader_extracts_text():
    loader = get_loader(SupportedFileType.TXT)
    content = b"Hello, Chronos AI!\nThis is a test document."
    pages = loader(content)
    assert len(pages) == 1
    assert "Hello, Chronos AI!" in pages[0][0]
    assert pages[0][1] == 1  # page number


def test_txt_loader_handles_latin1_encoding():
    loader = get_loader(SupportedFileType.TXT)
    content = "Café résumé naïve".encode("latin-1")
    pages = loader(content)
    assert len(pages) == 1
    assert len(pages[0][0]) > 0


def test_txt_loader_raises_on_empty_file():
    loader = get_loader(SupportedFileType.TXT)
    with pytest.raises(ApplicationException, match="empty"):
        loader(b"")


def test_md_loader_extracts_markdown():
    loader = get_loader(SupportedFileType.MARKDOWN)
    content = b"# Title\n\nSome **bold** text and a [link](http://example.com)."
    pages = loader(content)
    assert len(pages) == 1
    assert "Title" in pages[0][0]


# ─────────────────────────────────────────────────────────────────────────────
# Text Cleaning Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_clean_text_removes_control_characters():
    raw = "Hello\x00World\x08!"
    result = clean_text(raw)
    assert "\x00" not in result
    assert "\x08" not in result
    assert "Hello" in result


def test_clean_text_collapses_excessive_newlines():
    raw = "Line one\n\n\n\n\nLine two"
    result = clean_text(raw)
    assert "\n\n\n" not in result
    assert "Line one" in result
    assert "Line two" in result


def test_clean_text_trims_trailing_whitespace():
    raw = "Line with spaces   \nNext line  "
    result = clean_text(raw)
    for line in result.split("\n"):
        assert not line.endswith(" "), f"Line has trailing space: {repr(line)}"


def test_clean_text_normalizes_unicode():
    raw = "\u00e9"  # é as composed form
    result = clean_text(raw)
    assert len(result) > 0


def test_clean_text_returns_stripped_output():
    raw = "\n\n  Hello World  \n\n"
    result = clean_text(raw)
    assert result == "Hello World"


# ─────────────────────────────────────────────────────────────────────────────
# Chunking Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_chunk_text_produces_chunks():
    text = "This is a sample sentence. " * 50  # ~1350 chars
    chunks = chunk_text(text, page_number=1, document_id="doc-001")
    assert len(chunks) >= 2


def test_chunk_text_populates_metadata():
    text = "Word " * 200  # 1000 chars
    chunks = chunk_text(text, page_number=3, document_id="doc-001")
    for i, chunk in enumerate(chunks):
        assert chunk.document_id == "doc-001"
        assert chunk.page_number == 3
        assert chunk.word_count > 0
        assert chunk.chunk_index == i


def test_chunk_text_respects_index_offset():
    text = "Sentence. " * 100
    chunks = chunk_text(
        text, page_number=2, document_id="doc-001", chunk_index_offset=10
    )
    assert chunks[0].chunk_index == 10


def test_chunk_text_skips_empty_chunks():
    text = "A" * 700 + "\n\n" + "   " + "\n\n" + "B" * 700
    chunks = chunk_text(text, page_number=1, document_id="doc-001")
    for chunk in chunks:
        assert chunk.text.strip() != ""


# ─────────────────────────────────────────────────────────────────────────────
# IngestionService Pipeline Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_ingestion_service_processes_txt_file():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    text_content = ("This is a meaningful sentence about enterprise AI. " * 30).encode()
    document = await service.ingest(
        filename="test.txt",
        file_bytes=text_content,
        content_type="text/plain",
    )

    assert document.status == DocumentStatus.READY
    assert document.total_chunks > 0
    assert document.total_words > 0
    assert document.total_pages == 1


@pytest.mark.anyio
async def test_ingestion_service_processes_markdown_file():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    md_content = (
        "# Chronos AI Overview\n\n" "Chronos AI is a knowledge operating system. " * 20
    ).encode()

    document = await service.ingest(
        filename="readme.md",
        file_bytes=md_content,
        content_type="text/markdown",
    )

    assert document.status == DocumentStatus.READY
    assert document.total_chunks >= 1


@pytest.mark.anyio
async def test_ingestion_rejects_unsupported_file_type():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    with pytest.raises(ApplicationException, match="Unsupported file type"):
        await service.ingest(
            filename="data.csv",
            file_bytes=b"col1,col2\n1,2",
            content_type="text/csv",
        )


@pytest.mark.anyio
async def test_ingestion_rejects_oversized_file():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    # Simulate a 51MB file (limit is 50MB)
    huge_bytes = b"x" * (51 * 1024 * 1024)

    with pytest.raises(ApplicationException, match="exceeds the maximum"):
        await service.ingest(
            filename="huge.txt",
            file_bytes=huge_bytes,
            content_type="text/plain",
        )


@pytest.mark.anyio
async def test_ingestion_rejects_empty_file():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    with pytest.raises(ApplicationException):
        await service.ingest(
            filename="empty.txt",
            file_bytes=b"",
            content_type="text/plain",
        )


@pytest.mark.anyio
async def test_ingestion_resolves_file_type_by_extension():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    content = ("Enterprise AI knowledge systems. " * 20).encode()
    # Pass wrong MIME type but correct extension — extension should win
    document = await service.ingest(
        filename="report.txt",
        file_bytes=content,
        content_type="application/octet-stream",
    )
    assert document.file_type == SupportedFileType.TXT
    assert document.status == DocumentStatus.READY


@pytest.mark.anyio
async def test_ingested_chunks_are_persisted():
    repo = MockDocumentRepository()
    service = IngestionService(document_repository=repo)

    content = ("Detailed knowledge extraction pipeline testing. " * 30).encode()
    document = await service.ingest(
        filename="chunks_test.txt",
        file_bytes=content,
        content_type="text/plain",
    )

    chunks = await repo.get_chunks(document.id)
    assert len(chunks) == document.total_chunks
    assert all(c.document_id == document.id for c in chunks)
    assert all(c.text.strip() != "" for c in chunks)
