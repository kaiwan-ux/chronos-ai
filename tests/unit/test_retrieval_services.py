"""
Unit Tests — Phase 3 Retrieval Services

Tests all retrieval components in complete isolation using mocks:
- EmbeddingService  (deterministic mock vectors)
- BM25Service       (lexical scoring)
- HybridService     (score fusion math)
- RerankerService   (mock cross-encoder)
- RetrievalService  (pipeline orchestration with mock repo/services)
"""

import pytest

from src.application.services.bm25_service import BM25Service, tokenize
from src.application.services.embedding_service import EmbeddingService
from src.application.services.hybrid_service import HybridService
from src.application.services.reranker_service import RerankerService
from src.application.services.retrieval_service import RetrievalService
from src.core.exceptions import ApplicationException
from src.domain.entities import Document, DocumentChunk, DocumentStatus, SupportedFileType
from src.domain.repositories.document_repository import DocumentRepository
from src.domain.repositories.vector_repository import VectorRepository
from typing import Any, Dict, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# Test Doubles
# ─────────────────────────────────────────────────────────────────────────────


class MockDocumentRepository(DocumentRepository):
    def __init__(self) -> None:
        self._documents: dict[str, Document] = {}
        self._chunks: dict[str, list[DocumentChunk]] = {}

    async def save(self, doc: Document) -> Document:
        self._documents[doc.id] = doc
        return doc

    async def update(self, doc: Document) -> Document:
        self._documents[doc.id] = doc
        return doc

    async def get_by_id(self, document_id: str) -> Optional[Document]:
        return self._documents.get(document_id)

    async def list_all(self, skip: int = 0, limit: int = 100) -> list[Document]:
        return list(self._documents.values())[skip : skip + limit]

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

    async def get_chunk_by_id(self, chunk_id: str) -> Optional[DocumentChunk]:
        for chunks in self._chunks.values():
            for chunk in chunks:
                if chunk.id == chunk_id:
                    return chunk
        return None

    async def count(self) -> int:
        return len(self._documents)


class MockVectorRepository(VectorRepository):
    def __init__(self) -> None:
        self._store: dict[str, list[dict]] = {}

    async def initialize(self) -> None:
        pass

    async def upsert_chunks(self, document_id: str, chunks: list[dict]) -> None:
        self._store[document_id] = chunks

    async def search_similar(
        self,
        vector: list[float],
        limit: int = 50,
        filter_document_id: Optional[str] = None,
    ) -> list[dict]:
        results = []
        for doc_id, chunks in self._store.items():
            if filter_document_id and doc_id != filter_document_id:
                continue
            for chunk in chunks:
                results.append(
                    {
                        "chunk_id": chunk["id"],
                        "document_id": doc_id,
                        "score": 0.85,
                        "text": chunk["text"],
                        "page_number": chunk["page_number"],
                        "chunk_index": chunk["chunk_index"],
                        "word_count": chunk["word_count"],
                        "filename": chunk["filename"],
                        "file_type": chunk["file_type"],
                    }
                )
        return results[:limit]

    async def delete_document_vectors(self, document_id: str) -> None:
        self._store.pop(document_id, None)

    async def close(self) -> None:
        pass


def make_document(doc_id: str = "doc-001") -> Document:
    return Document(
        id=doc_id,
        filename="test.txt",
        file_type=SupportedFileType.TXT,
        file_size_bytes=1024,
        status=DocumentStatus.READY,
        total_chunks=3,
        total_pages=1,
        total_words=60,
    )


def make_chunks(doc_id: str = "doc-001", n: int = 3) -> list[DocumentChunk]:
    texts = [
        "Chronos AI is an enterprise knowledge operating system.",
        "The retrieval engine uses dense vector embeddings for search.",
        "BM25 lexical matching provides keyword-based document retrieval.",
    ]
    return [
        DocumentChunk(
            id=f"chunk-{i:03d}",
            document_id=doc_id,
            chunk_index=i,
            text=texts[i % len(texts)],
            page_number=1,
            word_count=len(texts[i % len(texts)].split()),
        )
        for i in range(n)
    ]


# ─────────────────────────────────────────────────────────────────────────────
# EmbeddingService Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_embedding_service_embed_query_returns_768_dims():
    svc = EmbeddingService()
    vec = svc.embed_query("test query")
    assert isinstance(vec, list)
    assert len(vec) == 768


def test_embedding_service_embed_query_is_normalized():
    import math

    svc = EmbeddingService()
    vec = svc.embed_query("enterprise knowledge retrieval")
    magnitude = math.sqrt(sum(v**2 for v in vec))
    assert abs(magnitude - 1.0) < 1e-4


def test_embedding_service_embed_documents_returns_correct_count():
    svc = EmbeddingService()
    texts = ["first chunk", "second chunk", "third chunk"]
    vecs = svc.embed_documents(texts)
    assert len(vecs) == 3
    assert all(len(v) == 768 for v in vecs)


def test_embedding_service_embed_documents_empty_list():
    svc = EmbeddingService()
    result = svc.embed_documents([])
    assert result == []


def test_embedding_service_deterministic_mock():
    svc = EmbeddingService()
    v1 = svc.embed_query("consistent query")
    v2 = svc.embed_query("consistent query")
    assert v1 == v2


# ─────────────────────────────────────────────────────────────────────────────
# BM25Service Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_tokenize_lowercases_and_splits():
    tokens = tokenize("Hello World! This is a TEST.")
    assert "hello" in tokens
    assert "world" in tokens
    assert "test" in tokens


def test_tokenize_ignores_punctuation():
    tokens = tokenize("comma, period. exclamation!")
    assert "," not in tokens
    assert "." not in tokens


def test_bm25_search_returns_matching_chunks():
    svc = BM25Service()
    chunks = make_chunks()
    results = svc.search("enterprise knowledge", chunks, limit=10)
    assert len(results) > 0
    assert all("chunk_id" in r for r in results)
    assert all("score" in r for r in results)


def test_bm25_search_returns_empty_for_no_match():
    svc = BM25Service()
    chunks = make_chunks()
    results = svc.search("xyzzy frobnicator quux", chunks, limit=10)
    assert results == []


def test_bm25_search_results_sorted_descending():
    svc = BM25Service()
    chunks = make_chunks()
    results = svc.search("retrieval embeddings", chunks, limit=10)
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_bm25_search_empty_chunks():
    svc = BM25Service()
    results = svc.search("query", [], limit=5)
    assert results == []


def test_bm25_search_respects_limit():
    svc = BM25Service()
    # Create many chunks, all matching
    chunks = [
        DocumentChunk(
            id=f"c-{i}",
            document_id="doc-001",
            chunk_index=i,
            text=f"enterprise knowledge document retrieval chunk {i}",
            page_number=1,
            word_count=6,
        )
        for i in range(20)
    ]
    results = svc.search("enterprise knowledge", chunks, limit=5)
    assert len(results) <= 5


# ─────────────────────────────────────────────────────────────────────────────
# HybridService Tests
# ─────────────────────────────────────────────────────────────────────────────


def _make_dense_hit(chunk_id: str, score: float) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "doc-001",
        "score": score,
        "text": f"Text for {chunk_id}",
        "page_number": 1,
        "chunk_index": 0,
        "word_count": 5,
        "filename": "test.txt",
        "file_type": "txt",
    }


def _make_bm25_hit(chunk_id: str, score: float) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "doc-001",
        "score": score,
        "text": f"Text for {chunk_id}",
        "page_number": 1,
        "chunk_index": 0,
        "word_count": 5,
    }


def test_hybrid_fusion_combines_hits():
    svc = HybridService()
    dense = [_make_dense_hit("c-1", 0.9), _make_dense_hit("c-2", 0.7)]
    bm25 = [_make_bm25_hit("c-1", 5.0), _make_bm25_hit("c-3", 3.0)]
    results = svc.fuse_results(dense, bm25)
    ids = {r["chunk_id"] for r in results}
    assert "c-1" in ids  # Appears in both
    assert "c-2" in ids  # Dense only
    assert "c-3" in ids  # Lexical only


def test_hybrid_fusion_sorted_by_score():
    svc = HybridService()
    dense = [_make_dense_hit("c-1", 0.9), _make_dense_hit("c-2", 0.4)]
    bm25 = [_make_bm25_hit("c-1", 8.0)]
    results = svc.fuse_results(dense, bm25)
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_hybrid_fusion_empty_both_lists():
    svc = HybridService()
    results = svc.fuse_results([], [])
    assert results == []


def test_hybrid_fusion_dense_only():
    svc = HybridService()
    dense = [_make_dense_hit("c-1", 0.9)]
    results = svc.fuse_results(dense, [])
    assert len(results) == 1
    assert results[0]["chunk_id"] == "c-1"
    assert results[0]["bm25_score"] == 0.0


def test_hybrid_fusion_scores_in_0_1_range():
    svc = HybridService()
    dense = [_make_dense_hit(f"c-{i}", 0.5 + i * 0.1) for i in range(5)]
    bm25 = [_make_bm25_hit(f"c-{i}", float(i * 2)) for i in range(5)]
    results = svc.fuse_results(dense, bm25)
    for r in results:
        assert 0.0 <= r["score"] <= 1.0 + 1e-9, f"Score out of bounds: {r['score']}"


# ─────────────────────────────────────────────────────────────────────────────
# RerankerService Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_reranker_adds_rerank_score():
    svc = RerankerService()
    candidates = [
        {"chunk_id": "c-1", "text": "enterprise knowledge retrieval", "document_id": "d-1",
         "page_number": 1, "chunk_index": 0, "word_count": 3, "score": 0.8,
         "dense_score": 0.8, "bm25_score": 0.0},
    ]
    results = svc.rerank("enterprise retrieval", candidates, limit=5)
    assert len(results) == 1
    assert "rerank_score" in results[0]


def test_reranker_respects_limit():
    svc = RerankerService()
    candidates = [
        {"chunk_id": f"c-{i}", "text": f"chunk text {i}", "document_id": "d-1",
         "page_number": 1, "chunk_index": i, "word_count": 3, "score": 0.5,
         "dense_score": 0.5, "bm25_score": 0.0}
        for i in range(10)
    ]
    results = svc.rerank("chunk text", candidates, limit=3)
    assert len(results) == 3


def test_reranker_returns_empty_for_no_candidates():
    svc = RerankerService()
    results = svc.rerank("query", [], limit=5)
    assert results == []


def test_reranker_sorts_descending():
    svc = RerankerService()
    candidates = [
        {"chunk_id": f"c-{i}", "text": f"text {i}", "document_id": "d-1",
         "page_number": 1, "chunk_index": i, "word_count": 2, "score": 0.5,
         "dense_score": 0.5, "bm25_score": 0.0}
        for i in range(5)
    ]
    results = svc.rerank("some query", candidates, limit=5)
    rerank_scores = [r["rerank_score"] for r in results]
    assert rerank_scores == sorted(rerank_scores, reverse=True)


# ─────────────────────────────────────────────────────────────────────────────
# RetrievalService Pipeline Tests
# ─────────────────────────────────────────────────────────────────────────────


def _build_retrieval_service(doc_repo: MockDocumentRepository) -> RetrievalService:
    from src.application.services.document_service import DocumentService

    doc_svc = DocumentService(document_repository=doc_repo)
    return RetrievalService(
        document_service=doc_svc,
        embedding_service=EmbeddingService(),
        vector_service=__import__(
            "src.application.services.vector_service", fromlist=["VectorService"]
        ).VectorService(vector_repository=MockVectorRepository()),
        bm25_service=BM25Service(),
        hybrid_service=HybridService(),
        reranker_service=RerankerService(),
    )


@pytest.mark.anyio
async def test_retrieval_service_index_document():
    repo = MockDocumentRepository()
    doc = make_document()
    await repo.save(doc)
    chunks = make_chunks(doc.id, n=3)
    await repo.save_chunks(chunks)

    svc = _build_retrieval_service(repo)
    total = await svc.index_document(doc.id)
    assert total == 3


@pytest.mark.anyio
async def test_retrieval_service_rejects_non_ready_document():
    repo = MockDocumentRepository()
    doc = make_document()
    doc.status = DocumentStatus.PROCESSING
    await repo.save(doc)

    svc = _build_retrieval_service(repo)
    with pytest.raises(ApplicationException, match="cannot be indexed"):
        await svc.index_document(doc.id)


@pytest.mark.anyio
async def test_retrieval_service_search_returns_results():
    repo = MockDocumentRepository()
    doc = make_document()
    await repo.save(doc)
    chunks = make_chunks(doc.id, n=3)
    await repo.save_chunks(chunks)

    svc = _build_retrieval_service(repo)
    await svc.index_document(doc.id)

    results = await svc.search("enterprise knowledge", limit=5)
    assert isinstance(results, list)
    # Results may or may not match depending on mock scoring
    for r in results:
        assert "chunk_id" in r
        assert "rerank_score" in r
        assert "score" in r


@pytest.mark.anyio
async def test_retrieval_service_search_raises_on_empty_query():
    repo = MockDocumentRepository()
    svc = _build_retrieval_service(repo)
    with pytest.raises(ApplicationException, match="cannot be empty"):
        await svc.search("   ", limit=5)


@pytest.mark.anyio
async def test_retrieval_service_delete_document_index():
    repo = MockDocumentRepository()
    doc = make_document()
    await repo.save(doc)
    chunks = make_chunks(doc.id)
    await repo.save_chunks(chunks)

    svc = _build_retrieval_service(repo)
    await svc.index_document(doc.id)
    # Should not raise
    await svc.delete_document_index(doc.id)


@pytest.mark.anyio
async def test_retrieval_service_reindex_document():
    repo = MockDocumentRepository()
    doc = make_document()
    await repo.save(doc)
    chunks = make_chunks(doc.id, n=2)
    await repo.save_chunks(chunks)

    svc = _build_retrieval_service(repo)
    total = await svc.reindex_document(doc.id)
    assert total == 2
