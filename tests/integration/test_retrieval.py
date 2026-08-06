"""
Integration Tests — Phase 3 Retrieval API Endpoints

Tests the full HTTP request/response cycle for:
  POST /documents/search
  POST /documents/{id}/index
  POST /documents/{id}/reindex
  DELETE /documents/{id}/index

Uses the shared in-memory test database (from conftest.py) and
the in-memory Qdrant client (APP_ENV=testing fallback).
"""

import io

import pytest
from fastapi import status
from fastapi.testclient import TestClient


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def upload_txt_document(client: TestClient, content: str = None) -> dict:
    """Helper: Upload a TXT document and return the response JSON."""
    if content is None:
        content = "Enterprise AI knowledge retrieval system architecture. " * 25
    files = {"file": ("test_retrieval.txt", io.BytesIO(content.encode()), "text/plain")}
    resp = client.post("/documents", files=files)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    return resp.json()


# ─────────────────────────────────────────────────────────────────────────────
# Index Endpoint Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_index_document_returns_200(client: TestClient) -> None:
    """POST /documents/{id}/index returns 200 with chunk count."""
    doc = upload_txt_document(client)
    doc_id = doc["id"]

    resp = client.post(f"/documents/{doc_id}/index")
    assert resp.status_code == status.HTTP_200_OK

    data = resp.json()
    assert data["success"] is True
    assert data["document_id"] == doc_id
    assert data["total_chunks"] > 0


def test_index_nonexistent_document_returns_404(client: TestClient) -> None:
    """POST /documents/{id}/index with unknown ID returns 404."""
    resp = client.post("/documents/ghost-doc-id/index")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


# ─────────────────────────────────────────────────────────────────────────────
# Reindex Endpoint Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_reindex_document_returns_200(client: TestClient) -> None:
    """POST /documents/{id}/reindex returns 200 after rebuild."""
    doc = upload_txt_document(client)
    doc_id = doc["id"]

    resp = client.post(f"/documents/{doc_id}/reindex")
    assert resp.status_code == status.HTTP_200_OK

    data = resp.json()
    assert data["success"] is True
    assert data["total_chunks"] > 0


def test_reindex_nonexistent_document_returns_404(client: TestClient) -> None:
    """POST /documents/{id}/reindex with unknown ID returns 404."""
    resp = client.post("/documents/missing-id/reindex")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


# ─────────────────────────────────────────────────────────────────────────────
# Search Endpoint Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_search_returns_200_with_results(client: TestClient) -> None:
    """POST /documents/search returns 200 with results list."""
    upload_txt_document(client)

    payload = {"query": "enterprise AI knowledge retrieval", "limit": 5}
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_200_OK

    data = resp.json()
    assert "query" in data
    assert "results" in data
    assert isinstance(data["results"], list)


def test_search_result_item_has_all_fields(client: TestClient) -> None:
    """Each search result contains the required score and metadata fields."""
    upload_txt_document(
        client, "The knowledge retrieval architecture is enterprise grade. " * 20
    )

    payload = {"query": "knowledge retrieval", "limit": 3}
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_200_OK

    results = resp.json()["results"]
    for item in results:
        assert "chunk_id" in item
        assert "document_id" in item
        assert "text" in item
        assert "dense_score" in item
        assert "bm25_score" in item
        assert "score" in item
        assert "rerank_score" in item
        assert "filename" in item
        assert "file_type" in item


def test_search_empty_query_returns_400(client: TestClient) -> None:
    """POST /documents/search with empty query returns 400."""
    payload = {"query": "   ", "limit": 5}
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


def test_search_custom_weights_accepted(client: TestClient) -> None:
    """POST /documents/search accepts custom dense/keyword weights."""
    upload_txt_document(client)

    payload = {
        "query": "knowledge system",
        "limit": 3,
        "dense_weight": 0.6,
        "keyword_weight": 0.4,
    }
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_200_OK


def test_search_filter_by_document_id(client: TestClient) -> None:
    """POST /documents/search with filter_document_id restricts results."""
    doc = upload_txt_document(client)
    doc_id = doc["id"]

    payload = {
        "query": "enterprise knowledge",
        "limit": 5,
        "filter_document_id": doc_id,
    }
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    # All results should be from the filtered document
    for item in resp.json()["results"]:
        assert item["document_id"] == doc_id


def test_search_limit_respected(client: TestClient) -> None:
    """POST /documents/search returns at most limit results."""
    upload_txt_document(client)

    payload = {"query": "AI knowledge", "limit": 2}
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    assert len(resp.json()["results"]) <= 2


def test_search_invalid_limit_returns_422(client: TestClient) -> None:
    """POST /documents/search with limit=0 returns 422 validation error."""
    payload = {"query": "query", "limit": 0}
    resp = client.post("/documents/search", json=payload)
    assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Delete Index Endpoint Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_delete_index_returns_200(client: TestClient) -> None:
    """DELETE /documents/{id}/index returns 200 confirmation."""
    doc = upload_txt_document(client)
    doc_id = doc["id"]

    resp = client.delete(f"/documents/{doc_id}/index")
    assert resp.status_code == status.HTTP_200_OK

    data = resp.json()
    assert data["success"] is True
    assert data["document_id"] == doc_id


def test_delete_index_nonexistent_returns_404(client: TestClient) -> None:
    """DELETE /documents/{id}/index with unknown ID returns 404."""
    resp = client.delete("/documents/unknown-id/index")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
