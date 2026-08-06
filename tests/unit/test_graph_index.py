"""
Unit tests for Phase 6 — GraphIndexService entity extraction pipeline.
All external dependencies (GraphRepository, GenerationService, DocumentRepository) are mocked.
"""
import uuid
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, UTC

from src.application.services.graph_index_service import GraphIndexService
from src.application.services.extraction_models import ExtractionResult, ExtractedEntity, ExtractedRelationship
from src.domain.entities import DocumentChunk, KGEntity, KGRelationship


def _make_chunk(index: int = 0, text: str = "Sample text about vLLM and Chronos AI.") -> DocumentChunk:
    return DocumentChunk(
        id=str(uuid.uuid4()),
        document_id="doc-001",
        chunk_index=index,
        text=text,
        page_number=1,
        word_count=len(text.split()),
    )


@pytest.fixture
def mock_graph_repo():
    repo = AsyncMock()
    repo.initialize = AsyncMock()
    repo.upsert_entities = AsyncMock()
    repo.upsert_relationships = AsyncMock()
    return repo


@pytest.fixture
def mock_doc_repo():
    repo = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=MagicMock(
        id="doc-001",
        graph_version=0,
        graph_indexed_at=None,
    ))
    repo.update = AsyncMock()
    return repo


@pytest.fixture
def mock_generation_service():
    svc = AsyncMock()
    return svc


def _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service) -> GraphIndexService:
    return GraphIndexService(
        document_repository=mock_doc_repo,
        graph_repository=mock_graph_repo,
        generation_service=mock_generation_service,
    )


@pytest.mark.asyncio
async def test_successful_entity_extraction_calls_upsert(mock_doc_repo, mock_graph_repo, mock_generation_service):
    """Successful structured LLM extraction → upsert_entities and upsert_relationships called."""
    extraction = ExtractionResult(
        entities=[
            ExtractedEntity(name="vLLM", type="TECHNOLOGY", properties={"role": "serving engine"}),
            ExtractedEntity(name="Chronos AI", type="PRODUCT"),
        ],
        relationships=[
            ExtractedRelationship(source="Chronos AI", target="vLLM", relation_type="USES"),
        ],
    )
    mock_generation_service.generate_structured = AsyncMock(return_value=extraction)

    service = _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service)
    chunks = [_make_chunk()]
    await service.index_document("doc-001", chunks, version=1)

    mock_graph_repo.upsert_entities.assert_called_once()
    args = mock_graph_repo.upsert_entities.call_args[0][0]
    entity_names = [e.name for e in args]
    assert "vLLM" in entity_names
    assert "Chronos AI" in entity_names

    mock_graph_repo.upsert_relationships.assert_called_once()


@pytest.mark.asyncio
async def test_malformed_llm_output_skips_chunk(mock_doc_repo, mock_graph_repo, mock_generation_service):
    """ValidationError from Pydantic parsing → chunk is skipped gracefully, no exception raised."""
    from pydantic import ValidationError
    mock_generation_service.generate_structured = AsyncMock(
        side_effect=Exception("Pydantic validation failed")
    )

    service = _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service)
    chunks = [_make_chunk()]
    # Should NOT raise
    await service.index_document("doc-001", chunks, version=1)

    mock_graph_repo.upsert_entities.assert_not_called()
    mock_graph_repo.upsert_relationships.assert_not_called()


@pytest.mark.asyncio
async def test_graph_version_updated_after_indexing(mock_doc_repo, mock_graph_repo, mock_generation_service):
    """graph_version and graph_indexed_at are updated on the document after indexing."""
    extraction = ExtractionResult(entities=[], relationships=[])
    mock_generation_service.generate_structured = AsyncMock(return_value=extraction)

    doc_mock = MagicMock()
    doc_mock.id = "doc-001"
    doc_mock.graph_version = 0
    doc_mock.graph_indexed_at = None
    mock_doc_repo.get_by_id = AsyncMock(return_value=doc_mock)

    service = _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service)
    await service.index_document("doc-001", [], version=2)

    mock_doc_repo.update.assert_called_once()
    updated_doc = mock_doc_repo.update.call_args[0][0]
    assert updated_doc.graph_version == 2
    assert updated_doc.graph_indexed_at is not None


@pytest.mark.asyncio
async def test_entity_types_are_extensible(mock_doc_repo, mock_graph_repo, mock_generation_service):
    """Entity types are stored as-is (extensible strings, not restricted to enum)."""
    extraction = ExtractionResult(
        entities=[
            ExtractedEntity(name="RAG Pipeline", type="ARCHITECTURE_PATTERN"),
            ExtractedEntity(name="Attention Mechanism", type="ML_CONCEPT"),
        ],
        relationships=[],
    )
    mock_generation_service.generate_structured = AsyncMock(return_value=extraction)
    service = _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service)
    await service.index_document("doc-001", [_make_chunk()], version=1)

    args = mock_graph_repo.upsert_entities.call_args[0][0]
    types = [e.type for e in args]
    assert "ARCHITECTURE_PATTERN" in types
    assert "ML_CONCEPT" in types


@pytest.mark.asyncio
async def test_multi_chunk_extraction_aggregates_all_entities(mock_doc_repo, mock_graph_repo, mock_generation_service):
    """All entities from all chunks are aggregated into a single upsert call."""
    def make_extraction(name: str):
        return ExtractionResult(
            entities=[ExtractedEntity(name=name, type="CONCEPT")],
            relationships=[],
        )

    mock_generation_service.generate_structured = AsyncMock(
        side_effect=[make_extraction("Alpha"), make_extraction("Beta")]
    )
    service = _make_service(mock_doc_repo, mock_graph_repo, mock_generation_service)
    chunks = [_make_chunk(0), _make_chunk(1)]
    await service.index_document("doc-001", chunks, version=1)

    args = mock_graph_repo.upsert_entities.call_args[0][0]
    entity_names = [e.name for e in args]
    assert "Alpha" in entity_names
    assert "Beta" in entity_names
