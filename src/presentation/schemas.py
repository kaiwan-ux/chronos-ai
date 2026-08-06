"""
Presentation Schemas — Pydantic V2 DTOs

Strictly separates API contracts from domain entities.
The presentation layer never returns raw domain dataclasses —
everything is mapped through these schemas.
"""

from datetime import datetime

from pydantic import BaseModel, Field

# ─────────────────────────────────────────────────────────────────────────────
# Auth Schemas (Phase 1)
# ─────────────────────────────────────────────────────────────────────────────


class LoginRequest(BaseModel):
    """Validation payload for account login."""

    email: str = Field(
        ...,
        description="Registered email address of the user",
        json_schema_extra={"example": "admin@chronos.ai"},
    )
    password: str = Field(
        ...,
        description="Account password",
        json_schema_extra={"example": "supersecureadminpassword123"},
    )


class TokenResponse(BaseModel):
    """Issued JWT access token response."""

    access_token: str = Field(..., description="JWT token credential string")
    token_type: str = Field("bearer", description="Authorization header schema type")


class UserResponse(BaseModel):
    """Public representation of the authenticated user profile."""

    id: str = Field(..., description="Unique user identifier")
    email: str = Field(..., description="Registered user email address")
    is_active: bool = Field(..., description="Whether the account is enabled")
    role: str = Field("member", description="Organization access role")

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────────────────
# Error Schemas (Phase 1)
# ─────────────────────────────────────────────────────────────────────────────


class ErrorDetail(BaseModel):
    field: str | None = Field(None, description="Target request field path")
    message: str = Field(..., description="Validation error description")
    type: str = Field(..., description="Validation check type label")


class ErrorResponsePayload(BaseModel):
    code: str = Field(..., description="Developer error code identifier")
    message: str = Field(..., description="Brief error statement")
    details: list[ErrorDetail] | None = Field(None, description="Validation details")
    success: bool = Field(False, description="Always False for errors")


class ErrorResponse(BaseModel):
    """Uniform error envelope returned for all exceptions."""

    error: ErrorResponsePayload


# ─────────────────────────────────────────────────────────────────────────────
# Health / Diagnostics Schemas (Phase 1)
# ─────────────────────────────────────────────────────────────────────────────


class HealthChecksDetail(BaseModel):
    database: str = Field(..., description="Database connectivity status")


class HealthStatusResponse(BaseModel):
    """Application health diagnostic payload."""

    status: str = Field(..., description="Overall health state")
    app_name: str = Field(..., description="Application name")
    environment: str = Field(..., description="Deployment environment")
    version: str = Field(..., description="API version tag")
    uptime_seconds: float = Field(..., description="Elapsed runtime in seconds")
    checks: HealthChecksDetail = Field(..., description="Component health checks")


class VersionResponse(BaseModel):
    """App version information."""

    app_name: str = Field(..., description="Application name")
    version: str = Field(..., description="Semantic version tag")
    environment: str = Field(..., description="Deployment environment")


# ─────────────────────────────────────────────────────────────────────────────
# Document Schemas (Phase 2)
# ─────────────────────────────────────────────────────────────────────────────


class DocumentUploadResponse(BaseModel):
    """Response returned immediately after a successful document upload."""

    id: str = Field(..., description="Unique document identifier")
    filename: str = Field(..., description="Original uploaded filename")
    file_type: str = Field(..., description="Detected file format (pdf, docx, txt, md)")
    file_size_bytes: int = Field(..., description="File size in bytes")
    status: str = Field(
        ..., description="Processing status: pending → processing → ready | failed"
    )
    total_chunks: int = Field(..., description="Number of text chunks produced")
    total_pages: int = Field(..., description="Total pages extracted")
    total_words: int = Field(..., description="Total word count across all chunks")
    created_at: datetime = Field(..., description="UTC timestamp of document creation")
    updated_at: datetime = Field(..., description="UTC timestamp of last status update")

    model_config = {"from_attributes": True}


class DocumentListItem(BaseModel):
    """Compact document summary for list endpoints."""

    id: str = Field(..., description="Unique document identifier")
    filename: str = Field(..., description="Original filename")
    file_type: str = Field(..., description="Detected file format")
    file_size_bytes: int = Field(..., description="File size in bytes")
    status: str = Field(..., description="Processing status")
    total_chunks: int = Field(..., description="Number of chunks")
    total_pages: int = Field(..., description="Total pages")
    total_words: int = Field(..., description="Total word count")
    created_at: datetime = Field(..., description="UTC creation timestamp")

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    total: int = Field(..., description="Total number of documents in the system")
    skip: int = Field(..., description="Number of documents skipped")
    limit: int = Field(..., description="Maximum documents returned")
    items: list[DocumentListItem] = Field(..., description="Document summaries")


class ChunkResponse(BaseModel):
    """A single text chunk with full metadata."""

    id: str = Field(..., description="Unique chunk identifier")
    document_id: str = Field(..., description="Parent document ID")
    chunk_index: int = Field(..., description="Zero-based position within the document")
    text: str = Field(..., description="Chunk text content")
    page_number: int = Field(..., description="Source page number")
    word_count: int = Field(..., description="Number of words in this chunk")
    created_at: datetime = Field(..., description="UTC creation timestamp")

    model_config = {"from_attributes": True}


class DocumentDetailResponse(BaseModel):
    """Full document detail including all text chunks."""

    id: str = Field(..., description="Unique document identifier")
    filename: str = Field(..., description="Original filename")
    file_type: str = Field(..., description="Detected file format")
    file_size_bytes: int = Field(..., description="File size in bytes")
    status: str = Field(..., description="Processing status")
    total_chunks: int = Field(..., description="Number of chunks")
    total_pages: int = Field(..., description="Total pages")
    total_words: int = Field(..., description="Total word count")
    error_message: str | None = Field(
        None, description="Error details if status=failed"
    )
    created_at: datetime = Field(..., description="UTC creation timestamp")
    updated_at: datetime = Field(..., description="UTC last-update timestamp")
    chunks: list[ChunkResponse] = Field(..., description="All extracted text chunks")

    model_config = {"from_attributes": True}


class DeleteResponse(BaseModel):
    """Confirmation of successful deletion."""

    success: bool = Field(True, description="Always True on successful deletion")
    message: str = Field(..., description="Human-readable confirmation message")
    document_id: str = Field(..., description="ID of the deleted document")


# ─────────────────────────────────────────────────────────────────────────────
# Retrieval & Search Schemas (Phase 3)
# ─────────────────────────────────────────────────────────────────────────────


class SearchRequest(BaseModel):
    """Validation schema for hybrid search queries."""

    query: str = Field(
        ...,
        description="Query text string for semantic and lexical evaluation",
        json_schema_extra={"example": "enterprise AI platform engineering"},
    )
    limit: int = Field(
        10,
        ge=1,
        le=100,
        description="Maximum fused and reranked results to return",
    )
    filter_document_id: str | None = Field(
        None,
        description="Optionally restrict search to chunks matching this document UUID",
    )
    dense_weight: float = Field(
        0.7,
        ge=0.0,
        le=1.0,
        description="Importance weight assigned to vector search scores",
    )
    keyword_weight: float = Field(
        0.3,
        ge=0.0,
        le=1.0,
        description="Importance weight assigned to BM25 keyword scores",
    )


class SearchResultItem(BaseModel):
    """Represents a single unified, fused, and reranked search match."""

    chunk_id: str = Field(..., description="Unique chunk UUID identifier")
    document_id: str = Field(..., description="Parent document UUID identifier")
    text: str = Field(..., description="Sanitized text content of the matching chunk")
    page_number: int = Field(..., description="Source page number")
    chunk_index: int = Field(..., description="Zero-based index within the document")
    word_count: int = Field(..., description="Total words in this chunk")
    filename: str = Field(..., description="Original filename of the source document")
    file_type: str = Field(..., description="Source file type (pdf, docx, txt, md)")
    dense_score: float = Field(..., description="Raw vector similarity score")
    bm25_score: float = Field(..., description="Raw BM25 lexical relevance score")
    score: float = Field(..., description="Combined, normalized, and weighted hybrid score")
    rerank_score: float = Field(..., description="Cross-encoder reranking score")


class SearchResponse(BaseModel):
    """Search response wrapper containing list of matches."""

    query: str = Field(..., description="The query string evaluated")
    results: list[SearchResultItem] = Field(
        ..., description="Ordered list of best hybrid search matches"
    )


class IndexReceipt(BaseModel):
    """Receipt returned on successful document indexing."""

    success: bool = Field(True, description="Always True on index success")
    message: str = Field(..., description="Indexing result details")
    document_id: str = Field(..., description="UUID of document indexed")
    total_chunks: int = Field(
        ..., description="Number of text chunks indexed in vector store"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Chat & RAG Schemas (Phase 4)
# ─────────────────────────────────────────────────────────────────────────────


class ChatRequest(BaseModel):
    """Validation schema for incoming chat requests."""

    message: str = Field(
        ...,
        description="User question/message to evaluate in the RAG pipeline",
        json_schema_extra={"example": "What is the hybrid retrieval architecture?"},
    )
    conversation_id: str | None = Field(
        None,
        description="Optionally continue an existing conversation session UUID",
    )
    limit: int = Field(
        8,
        ge=1,
        le=50,
        description="Maximum source documents to retrieve for prompting context",
    )


class CitationResponse(BaseModel):
    """Represents a source chunk citation used in formulation of response."""

    document_id: str = Field(..., description="Unique parent document UUID")
    filename: str = Field(..., description="Original filename of the source document")
    page_number: int = Field(..., description="Page number of the source chunk")
    text: str = Field(..., description="Snippet text matching context")
    score: float = Field(..., description="Relevance score of source chunk")


class ChatResponse(BaseModel):
    """Response returned for a synchronous chat request."""

    conversation_id: str = Field(..., description="Conversation session UUID")
    message_id: str = Field(..., description="Assigned assistant message UUID")
    role: str = Field("assistant", description="Role of the responding chat entity")
    content: str = Field(..., description="Generated assistant answer text")
    citations: list[CitationResponse] = Field(..., description="Document sources used")
    created_at: datetime = Field(..., description="UTC timestamp of response creation")


class ConversationResponse(BaseModel):
    """Summarized conversation metadata item."""

    id: str = Field(..., description="Unique conversation session UUID")
    title: str = Field(..., description="Dynamic summarized conversation title")
    created_at: datetime = Field(..., description="Creation UTC timestamp")
    updated_at: datetime = Field(..., description="Last updated UTC timestamp")

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    """Single historical message within a conversation."""

    id: str = Field(..., description="Unique message UUID")
    role: str = Field(..., description="Role: user | assistant")
    content: str = Field(..., description="Message text content")
    citations: list[CitationResponse] = Field(default_factory=list, description="Citations used")
    created_at: datetime = Field(..., description="UTC message timestamp")

    model_config = {"from_attributes": True}


class ConversationDetailResponse(BaseModel):
    """Detailed view of a conversation thread including all messages."""

    id: str = Field(..., description="Unique conversation session UUID")
    title: str = Field(..., description="Conversation title")
    messages: list[MessageResponse] = Field(..., description="History of messages in session")
    created_at: datetime = Field(..., description="Creation UTC timestamp")
    updated_at: datetime = Field(..., description="Last updated UTC timestamp")

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────────────────
# Assistant & Reasoning Agent Schemas (Phase 5)
# ─────────────────────────────────────────────────────────────────────────────


class AssistantChatRequest(BaseModel):
    """Validation schema for reasoning assistant chat queries."""

    message: str = Field(
        ...,
        description="User query to process via the agent reasoning graph",
        json_schema_extra={"example": "Compare Phase 2 ingestion with Phase 3 retrieval architecture."},
    )
    conversation_id: str | None = Field(
        None,
        description="Optionally continue an active conversation thread UUID",
    )
    limit: int = Field(
        8,
        ge=1,
        le=50,
        description="Limit context chunks per document search node execution",
    )
    retrieval_strategy: str = Field(
        "auto",
        description="Optional strategy override: auto | hybrid | graph | combined"
    )


class ObservabilityMetadataResponse(BaseModel):
    """Observability metadata logs tracing node executions and performance metrics."""

    node_order: list[str] = Field(..., description="Chronological sequence of node executions")
    latencies: dict[str, float] = Field(..., description="Latency breakdown in seconds per node")
    retries: int = Field(..., description="Total retrieval retry counts executed")
    reflection_count: int = Field(..., description="Context evaluation reflection counts executed")
    total_latency: float | None = Field(None, description="Total execution runtime in seconds")
    retrieval_strategy: str = Field("auto", description="Strategy executed by selector node")
    graph_fallback_triggered: bool = Field(False, description="Whether fallback from graph search to hybrid search was triggered")


class AssistantChatResponse(BaseModel):
    """Response returned for reasoning assistant chat request."""

    conversation_id: str = Field(..., description="Conversation session UUID")
    message_id: str = Field(..., description="Assigned assistant message UUID")
    role: str = Field("assistant", description="Responding entity role")
    content: str = Field(..., description="Synthesized grounded answer")
    citations: list[CitationResponse] = Field(..., description="Mapped sources")
    created_at: datetime = Field(..., description="Creation UTC timestamp")
    observability: ObservabilityMetadataResponse = Field(..., description="Workflow execution metadata metrics")


# ─────────────────────────────────────────────────────────────────────────────
# Knowledge Graph Schemas (Phase 6)
# ─────────────────────────────────────────────────────────────────────────────


class GraphIndexReceipt(BaseModel):
    """Receipt returned on successful document graph indexing request."""

    document_id: str = Field(..., description="UUID of document being indexed")
    status: str = Field(..., description="Indexing request status")
    message: str = Field(..., description="Status description details")
    graph_version: int = Field(..., description="Version of the indexed graph representation")


class GraphSearchRequest(BaseModel):
    """Validation schema for direct graph queries."""

    query: str = Field(
        ...,
        description="Query text string to lookup matching entities in graph",
        json_schema_extra={"example": "vLLM"},
    )
    limit: int = Field(
        10,
        ge=1,
        le=50,
        description="Maximum matched entities and related context to return",
    )
    depth: int = Field(
        2,
        ge=1,
        le=3,
        description="Search depth for neighborhood traversal",
    )


class GraphSearchResultItem(BaseModel):
    """Represents a matched entity and its immediate sub-graph neighborhood context."""

    entity_name: str = Field(..., description="Name of the matched entity")
    entity_type: str = Field(..., description="Extensible entity type label")
    related_entities: list[str] = Field(default_factory=list, description="List of related entity names")
    relationships: list[str] = Field(default_factory=list, description="Descriptive list of relationship types")
    score: float = Field(..., description="Graph matching relevance score")


class GraphSearchResponse(BaseModel):
    """Response envelope for graph searches."""

    query: str = Field(..., description="The query string evaluated")
    results: list[GraphSearchResultItem] = Field(..., description="Sub-graph matches")


class GraphStatisticsResponse(BaseModel):
    """Global node/edge statistics for Neo4j store."""

    node_count: int = Field(..., description="Total entity nodes stored")
    edge_count: int = Field(..., description="Total relationship edges stored")
    entity_type_distribution: dict[str, int] = Field(..., description="Breakdown of entity counts by type")


class GraphDeleteResponse(BaseModel):
    """Confirmation payload of successful graph data deletion."""

    document_id: str = Field(..., description="ID of document whose graph data was wiped")
    success: bool = Field(True, description="Always True on successful deletion")
    message: str = Field(..., description="Human-readable confirmation statement")





# ─────────────────────────────────────────────────────────────────────────────
# Evaluation Schemas (Phase 7)
# ─────────────────────────────────────────────────────────────────────────────


class EvalSampleRequest(BaseModel):
    """A single ground-truth RAG sample for evaluation."""

    question: str = Field(
        ...,
        description="The query/question used for RAG retrieval and generation",
        json_schema_extra={"example": "What is the hybrid retrieval architecture?"},
    )
    answer: str = Field(
        ...,
        description="The generated answer from the RAG pipeline",
    )
    contexts: list[str] = Field(
        ...,
        description="List of retrieved context chunks used for generation",
    )
    ground_truth: str | None = Field(
        None,
        description="Optional known correct answer for comparison metrics",
    )


class EvalRunRequest(BaseModel):
    """Request body for triggering an evaluation pipeline run."""

    samples: list[EvalSampleRequest] = Field(
        ...,
        description="Batch of RAG samples to evaluate",
        min_length=1,
    )
    eval_type: str = Field(
        "both",
        description="Evaluation type: ragas | deepeval | both",
    )
    experiment_name: str | None = Field(
        None,
        description="MLflow experiment name to log results under",
    )
    synchronous: bool = Field(
        False,
        description="If true, run evaluation inline and return results. Otherwise runs in background.",
    )


class EvalRunResponse(BaseModel):
    """Response returned when an evaluation run is submitted or completed."""

    status: str = Field(..., description="submitted | completed | failed")
    message: str = Field(..., description="Human-readable status message")
    sample_count: int = Field(..., description="Number of samples evaluated")
    experiment_name: str = Field(..., description="MLflow experiment name used")
    ragas_scores: dict[str, float] | None = Field(
        None, description="RAGAS metric scores (only present on synchronous runs)"
    )
    deepeval_scores: dict[str, float] | None = Field(
        None, description="DeepEval metric scores (only present on synchronous runs)"
    )
    duration_seconds: float | None = Field(
        None, description="Total evaluation duration in seconds"
    )
