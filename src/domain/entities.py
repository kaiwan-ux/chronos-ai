import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


@dataclass
class User:
    """
    Pure Domain representation of a User entity.
    Free of frameworks, databases, and schemas.
    """

    email: str
    hashed_password: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    is_active: bool = True
    role: str = "member"


class DocumentStatus(str, Enum):
    """Lifecycle states for a document moving through the ingestion pipeline."""

    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class SupportedFileType(str, Enum):
    """File formats supported by the ingestion pipeline."""

    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    MARKDOWN = "md"


@dataclass
class DocumentChunk:
    """
    A single text chunk extracted from a parent document.
    Contains rich metadata for future retrieval and indexing phases.
    """

    document_id: str
    chunk_index: int
    text: str
    page_number: int
    word_count: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class Document:
    """
    Pure Domain representation of an ingested document.
    Stores metadata and tracks the processing lifecycle state.
    Chunks are resolved separately via the repository.
    """

    filename: str
    file_type: SupportedFileType
    file_size_bytes: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: DocumentStatus = DocumentStatus.PENDING
    total_chunks: int = 0
    total_pages: int = 0
    total_words: int = 0
    error_message: str | None = None
    graph_version: int = 0
    graph_indexed_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class Citation:
    """
    Pure Domain representation of a retrieved context citation source.
    """

    document_id: str
    filename: str
    page_number: int
    text: str
    score: float


@dataclass
class Message:
    """
    Pure Domain representation of a chat conversation message.
    """

    conversation_id: str
    role: str  # "user" | "assistant"
    content: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    citations: list[Citation] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class Conversation:
    """
    Pure Domain representation of a chat conversation thread.
    """

    title: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class KGEntity:
    """
    Knowledge Graph Entity node representation.
    """
    name: str
    type: str  # Extensible string
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    properties: dict[str, str] = field(default_factory=dict)
    document_id: str | None = None
    chunk_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class KGRelationship:
    """
    Knowledge Graph relationship edge representation.
    """
    source_id: str  # id of source KGEntity
    target_id: str  # id of target KGEntity
    relation_type: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    properties: dict[str, str] = field(default_factory=dict)
    document_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class GraphSearchResult:
    """
    Unified result for graph-based retrieval queries.
    """
    entity_name: str
    entity_type: str
    related_entities: list[str] = field(default_factory=list)
    relationships: list[str] = field(default_factory=list)
    source_chunk_ids: list[str] = field(default_factory=list)
    score: float = 0.0

