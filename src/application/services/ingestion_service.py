"""
Document Ingestion Service — Application Layer

Implements the full ingestion pipeline:
  1. File validation (size, extension, MIME)
  2. Loader Factory → selects the correct parser per file type
  3. Text extraction → raw content + page mapping
  4. Text cleaning → removes formatting artifacts
  5. Recursive chunking → LangChain RecursiveCharacterTextSplitter
  6. Metadata enrichment → page, word count, timestamps
  7. Persistence → via DocumentRepository interface

All business logic lives here. No FastAPI, SQLAlchemy, or file I/O
concerns leak into this layer — those are resolved by injected dependencies.
"""

import asyncio
import io
import logging
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any, List, Optional, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.core.config import settings
from src.core.exceptions import ApplicationException
from src.domain.entities import (
    Document,
    DocumentChunk,
    DocumentStatus,
    SupportedFileType,
)
from src.domain.repositories.document_repository import DocumentRepository

logger = logging.getLogger("chronos.application.ingestion")

# ── Supported MIME types mapped to internal file type enum ─────────────────
MIME_TYPE_MAP = {
    "application/pdf": SupportedFileType.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": SupportedFileType.DOCX,
    "text/plain": SupportedFileType.TXT,
    "text/markdown": SupportedFileType.MARKDOWN,
    "text/x-markdown": SupportedFileType.MARKDOWN,
}

EXTENSION_MAP = {
    ".pdf": SupportedFileType.PDF,
    ".docx": SupportedFileType.DOCX,
    ".txt": SupportedFileType.TXT,
    ".md": SupportedFileType.MARKDOWN,
    ".markdown": SupportedFileType.MARKDOWN,
}


# ─────────────────────────────────────────────────────────────────────────────
# Loader Factory
# ─────────────────────────────────────────────────────────────────────────────


def _load_pdf(file_bytes: bytes) -> list[tuple[str, int]]:
    """
    Parse a PDF using PyMuPDF (fitz).
    Returns a list of (page_text, page_number) tuples.
    Page numbers are 1-indexed.
    """
    try:
        import fitz  # PyMuPDF
    except ImportError as e:
        raise ApplicationException(
            "PyMuPDF is not installed. Add pymupdf to requirements.txt."
        ) from e

    pages: list[tuple[str, int]] = []
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text("text")
            if text.strip():
                pages.append((text, page_num))

    if not pages:
        raise ApplicationException(
            "PDF contains no extractable text. It may be a scanned image-only PDF."
        )
    return pages


def _load_docx(file_bytes: bytes) -> list[tuple[str, int]]:
    """
    Parse a DOCX using python-docx.
    DOCX has no native page numbering — entire content is returned as page 1.
    """
    try:
        import docx
    except ImportError as e:
        raise ApplicationException(
            "python-docx is not installed. Add python-docx to requirements.txt."
        ) from e

    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        raise ApplicationException("DOCX file contains no text content.")

    full_text = "\n\n".join(paragraphs)
    return [(full_text, 1)]


def _load_text(file_bytes: bytes) -> list[tuple[str, int]]:
    """
    Parse plain text or Markdown. Decodes as UTF-8 with fallback to latin-1.
    Returns the full content as a single page (page 1).
    """
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = file_bytes.decode("latin-1")

    text = text.strip()
    if not text:
        raise ApplicationException("Text file is empty.")
    return [(text, 1)]


def get_loader(file_type: SupportedFileType):
    """
    Loader Factory — selects the correct parser function by file type.
    Returns a callable that accepts raw bytes and returns page tuples.
    """
    loaders = {
        SupportedFileType.PDF: _load_pdf,
        SupportedFileType.DOCX: _load_docx,
        SupportedFileType.TXT: _load_text,
        SupportedFileType.MARKDOWN: _load_text,
    }
    loader = loaders.get(file_type)
    if not loader:
        raise ApplicationException(
            f"No loader available for file type: {file_type.value}"
        )
    return loader


# ─────────────────────────────────────────────────────────────────────────────
# Text Cleaning
# ─────────────────────────────────────────────────────────────────────────────


def clean_text(raw: str) -> str:
    """
    Remove formatting artifacts from extracted text:
    - Normalize unicode characters (NFC form)
    - Strip null bytes and control characters
    - Collapse excessive whitespace (3+ newlines → 2)
    - Trim leading/trailing whitespace per line
    """
    # Normalize unicode (e.g., curly quotes, em-dashes)
    text = unicodedata.normalize("NFC", raw)

    # Strip null bytes and non-printable control characters (except newline/tab)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Collapse 3+ consecutive newlines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Remove trailing whitespace from each line
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)

    return text.strip()


# ─────────────────────────────────────────────────────────────────────────────
# Chunking
# ─────────────────────────────────────────────────────────────────────────────


def chunk_text(
    text: str,
    page_number: int,
    document_id: str,
    chunk_index_offset: int = 0,
) -> list[DocumentChunk]:
    """
    Split extracted page text into overlapping chunks using LangChain's
    RecursiveCharacterTextSplitter.

    Chunk parameters are drawn from application settings (CHUNK_SIZE / CHUNK_OVERLAP)
    so they can be tuned via environment variables without code changes.

    Args:
        text: Cleaned text content of one page.
        page_number: Source page number for metadata.
        document_id: Parent document UUID.
        chunk_index_offset: Starting index for global chunk numbering.

    Returns:
        List of DocumentChunk domain entities with full metadata.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        length_function=len,
        # Split on natural text boundaries, smallest to largest
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    raw_chunks = splitter.split_text(text)
    chunks: list[DocumentChunk] = []

    for i, chunk_text_content in enumerate(raw_chunks):
        chunk_text_content = chunk_text_content.strip()
        if not chunk_text_content:
            continue

        word_count = len(chunk_text_content.split())
        chunks.append(
            DocumentChunk(
                document_id=document_id,
                chunk_index=chunk_index_offset + i,
                text=chunk_text_content,
                page_number=page_number,
                word_count=word_count,
            )
        )

    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# Ingestion Service
# ─────────────────────────────────────────────────────────────────────────────


class IngestionService:
    """
    Orchestrates the full document ingestion pipeline.

    Depends on the DocumentRepository abstraction — never on concrete
    storage implementations. The pipeline is:

        validate → load → clean → chunk → persist → update status
    """

    def __init__(
        self,
        document_repository: DocumentRepository,
        retrieval_service: Optional[Any] = None,
    ) -> None:
        self._repo = document_repository
        self._retrieval_service = retrieval_service

    def _resolve_file_type(self, filename: str, content_type: str) -> SupportedFileType:
        """
        Resolve file type from filename extension (primary) or MIME type (fallback).
        Raises ApplicationException if the file type is unsupported.
        """
        import os

        _, ext = os.path.splitext(filename.lower())
        if ext in EXTENSION_MAP:
            return EXTENSION_MAP[ext]

        mime_type = (content_type or "").lower().split(";")[0].strip()
        if mime_type in MIME_TYPE_MAP:
            return MIME_TYPE_MAP[mime_type]

        raise ApplicationException(
            f"Unsupported file type. Got extension '{ext}' / MIME '{content_type}'. "
            f"Supported: PDF, DOCX, TXT, Markdown."
        )

    def _validate_file(
        self, filename: str, file_size: int, content_type: str
    ) -> SupportedFileType:
        """
        Validate file before processing:
        - Unsupported extension check
        - File size limit check
        """
        if not filename or filename.strip() == "":
            raise ApplicationException("Filename cannot be empty.")

        file_type = self._resolve_file_type(filename, content_type)

        if file_size > settings.max_file_size_bytes:
            raise ApplicationException(
                f"File '{filename}' exceeds the maximum allowed size of "
                f"{settings.MAX_FILE_SIZE_MB}MB. "
                f"Received: {file_size / (1024 * 1024):.1f}MB."
            )

        if file_size == 0:
            raise ApplicationException(f"File '{filename}' is empty.")

        return file_type

    async def ingest(
        self,
        filename: str,
        file_bytes: bytes,
        content_type: str,
    ) -> Document:
        """
        Run the complete ingestion pipeline for a single document.

        Steps:
          1. Validate filename, size, and type
          2. Create a PENDING document record
          3. Mark as PROCESSING
          4. Load text using the appropriate loader
          5. Clean extracted text
          6. Split into chunks with metadata
          7. Persist chunks
          8. Update document to READY with aggregated stats
          9. Return final Document entity

        On any failure, the document is marked FAILED with an error message.
        """
        # ── Step 1: Validate ──────────────────────────────────────────────
        file_size = len(file_bytes)
        file_type = self._validate_file(filename, file_size, content_type)

        logger.info(
            f"Starting ingestion: {filename}",
            extra={
                "doc_filename": filename,
                "file_type": file_type.value,
                "file_size_bytes": file_size,
            },
        )

        # ── Step 2: Create PENDING document record ─────────────────────────
        document = Document(
            filename=filename,
            file_type=file_type,
            file_size_bytes=file_size,
            status=DocumentStatus.PENDING,
        )
        document = await self._repo.save(document)

        # ── Step 3: Mark as PROCESSING ────────────────────────────────────
        document.status = DocumentStatus.PROCESSING
        document.updated_at = datetime.now(UTC)
        await self._repo.update(document)

        try:
            # ── Step 4: Load text via Loader Factory ──────────────────────
            loader_fn = get_loader(file_type)
            pages: list[tuple[str, int]] = await asyncio.to_thread(
                loader_fn, file_bytes
            )

            # ── Step 5 & 6: Clean + Chunk ─────────────────────────────────
            all_chunks: list[DocumentChunk] = []
            global_chunk_index = 0

            for raw_text, page_number in pages:
                cleaned = clean_text(raw_text)
                if not cleaned:
                    continue

                page_chunks = chunk_text(
                    text=cleaned,
                    page_number=page_number,
                    document_id=document.id,
                    chunk_index_offset=global_chunk_index,
                )
                all_chunks.extend(page_chunks)
                global_chunk_index += len(page_chunks)

            if not all_chunks:
                raise ApplicationException(
                    "Document produced no text chunks after processing. "
                    "It may be empty or contain only non-textual content."
                )

            # ── Step 7: Persist chunks ─────────────────────────────────────
            await self._repo.save_chunks(all_chunks)

            # ── Step 8: Update document to READY ──────────────────────────
            total_words = sum(c.word_count for c in all_chunks)
            document.status = DocumentStatus.READY
            document.total_chunks = len(all_chunks)
            document.total_pages = len(pages)
            document.total_words = total_words
            document.updated_at = datetime.now(UTC)
            await self._repo.update(document)

            # Ingestion complete (indexing is handled asynchronously via endpoint background tasks)

            logger.info(
                f"Ingestion complete: {filename}",
                extra={
                    "document_id": document.id,
                    "total_chunks": len(all_chunks),
                    "total_pages": len(pages),
                    "total_words": total_words,
                },
            )

            return document

        except ApplicationException:
            # Re-raise domain errors after marking document as failed
            document.status = DocumentStatus.FAILED
            document.error_message = "Document processing failed. See logs for details."
            document.updated_at = datetime.now(UTC)
            await self._repo.update(document)
            raise

        except Exception as err:
            logger.exception(
                f"Unexpected error during ingestion of '{filename}': {err}"
            )
            document.status = DocumentStatus.FAILED
            document.error_message = (
                f"Unexpected processing error: {type(err).__name__}"
            )
            document.updated_at = datetime.now(UTC)
            await self._repo.update(document)
            raise ApplicationException(
                f"Failed to process document '{filename}': {type(err).__name__}"
            ) from err
