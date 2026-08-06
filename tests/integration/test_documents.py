"""
Integration Tests — Document API Endpoints

Tests the full HTTP request → response cycle for document endpoints.
Uses an in-memory SQLite database (separate from production) created
fresh for each test session via the conftest fixture overrides.
"""

import io

from fastapi import status
from fastapi.testclient import TestClient

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def make_txt_upload(content: str = None, filename: str = "test.txt"):
    """Build a multipart file upload tuple for a text file."""
    if content is None:
        content = "Enterprise AI knowledge extraction. " * 30
    return {
        "file": (filename, io.BytesIO(content.encode()), "text/plain"),
    }


def make_md_upload(content: str = None, filename: str = "readme.md"):
    """Build a multipart file upload tuple for a markdown file."""
    if content is None:
        content = "# Test\n\nThis is a markdown document. " * 25
    return {
        "file": (filename, io.BytesIO(content.encode()), "text/markdown"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Upload Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_upload_txt_document_returns_201(client: TestClient) -> None:
    """Successful text file upload returns 201 with document metadata."""
    response = client.post("/documents", files=make_txt_upload())

    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["status"] == "ready"
    assert data["filename"] == "test.txt"
    assert data["file_type"] == "txt"
    assert data["total_chunks"] > 0
    assert data["total_words"] > 0
    assert "id" in data
    assert "created_at" in data


def test_upload_markdown_document_returns_201(client: TestClient) -> None:
    """Successful markdown upload returns 201."""
    response = client.post("/documents", files=make_md_upload())

    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["status"] == "ready"
    assert data["file_type"] == "md"


def test_upload_unsupported_file_type_returns_400(client: TestClient) -> None:
    """Upload of an unsupported file type returns 400."""
    files = {
        "file": ("data.csv", io.BytesIO(b"col1,col2\n1,2"), "text/csv"),
    }
    response = client.post("/documents", files=files)
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    data = response.json()
    assert "error" in data
    assert data["error"]["success"] is False


def test_upload_empty_file_returns_400(client: TestClient) -> None:
    """Upload of an empty file returns 400."""
    files = {
        "file": ("empty.txt", io.BytesIO(b""), "text/plain"),
    }
    response = client.post("/documents", files=files)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_upload_has_correlation_id_header(client: TestClient) -> None:
    """Every response includes an X-Correlation-ID header."""
    response = client.post("/documents", files=make_txt_upload())
    assert "X-Correlation-ID" in response.headers


# ─────────────────────────────────────────────────────────────────────────────
# List Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_list_documents_returns_200(client: TestClient) -> None:
    """GET /documents returns 200 with pagination envelope."""
    response = client.get("/documents")

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert "skip" in data
    assert "limit" in data
    assert isinstance(data["items"], list)


def test_list_documents_contains_uploaded(client: TestClient) -> None:
    """Uploaded documents appear in the list response."""
    # Upload first
    client.post("/documents", files=make_txt_upload(filename="findme.txt"))

    response = client.get("/documents")
    data = response.json()
    filenames = [item["filename"] for item in data["items"]]
    assert "findme.txt" in filenames


def test_list_documents_pagination_params(client: TestClient) -> None:
    """Pagination query parameters are reflected in the response."""
    response = client.get("/documents?skip=0&limit=5")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["skip"] == 0
    assert data["limit"] == 5


# ─────────────────────────────────────────────────────────────────────────────
# Retrieve Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_get_document_returns_detail_with_chunks(client: TestClient) -> None:
    """GET /documents/{id} returns full document with chunks array."""
    # Upload first
    upload_resp = client.post("/documents", files=make_txt_upload())
    doc_id = upload_resp.json()["id"]

    response = client.get(f"/documents/{doc_id}")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["id"] == doc_id
    assert "chunks" in data
    assert isinstance(data["chunks"], list)
    assert len(data["chunks"]) > 0

    # Verify chunk structure
    chunk = data["chunks"][0]
    assert "id" in chunk
    assert "chunk_index" in chunk
    assert "text" in chunk
    assert "page_number" in chunk
    assert "word_count" in chunk


def test_get_document_not_found_returns_404(client: TestClient) -> None:
    """GET /documents/{id} for a non-existent document returns 404."""
    response = client.get("/documents/nonexistent-uuid")
    assert response.status_code == status.HTTP_404_NOT_FOUND

    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "EntityNotFoundException"


# ─────────────────────────────────────────────────────────────────────────────
# Delete Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_delete_document_returns_200(client: TestClient) -> None:
    """DELETE /documents/{id} returns 200 confirmation."""
    upload_resp = client.post("/documents", files=make_txt_upload())
    doc_id = upload_resp.json()["id"]

    delete_resp = client.delete(f"/documents/{doc_id}")
    assert delete_resp.status_code == status.HTTP_200_OK

    data = delete_resp.json()
    assert data["success"] is True
    assert data["document_id"] == doc_id


def test_delete_document_removes_from_list(client: TestClient) -> None:
    """After deletion, document no longer appears in list."""
    upload_resp = client.post(
        "/documents", files=make_txt_upload(filename="todelete.txt")
    )
    doc_id = upload_resp.json()["id"]

    client.delete(f"/documents/{doc_id}")

    list_resp = client.get("/documents")
    filenames = [item["filename"] for item in list_resp.json()["items"]]
    assert "todelete.txt" not in filenames


def test_delete_document_get_returns_404_after_deletion(client: TestClient) -> None:
    """After deletion, GET /documents/{id} returns 404."""
    upload_resp = client.post("/documents", files=make_txt_upload())
    doc_id = upload_resp.json()["id"]

    client.delete(f"/documents/{doc_id}")

    get_resp = client.get(f"/documents/{doc_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


def test_delete_nonexistent_document_returns_404(client: TestClient) -> None:
    """DELETE /documents/{id} for missing document returns 404."""
    response = client.delete("/documents/ghost-document-id")
    assert response.status_code == status.HTTP_404_NOT_FOUND
