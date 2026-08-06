from fastapi import status
from fastapi.testclient import TestClient


def test_get_health_endpoint(client: TestClient) -> None:
    """
    Verifies GET /health endpoint returns a 200 OK and expected diagnostic schema.
    Also validates that X-Correlation-ID response header is present.
    """
    response = client.get("/health")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["status"] == "healthy"
    assert "uptime_seconds" in data
    assert data["checks"]["database"] == "connected"

    # Verify Correlation ID header
    assert "X-Correlation-ID" in response.headers


def test_get_version_endpoint(client: TestClient) -> None:
    """
    Verifies GET /version returns 200 OK and version info.
    """
    response = client.get("/version")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert "version" in data
    assert "app_name" in data


def test_post_login_successful(client: TestClient) -> None:
    """
    Verifies POST /login returns 200 OK and signed access token for valid credentials.
    """
    payload = {
        "email": "admin@chronos.ai",
        "password": "supersecureadminpassword123",
    }
    response = client.post("/login", json=payload)
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_post_login_invalid_credentials(client: TestClient) -> None:
    """
    Verifies POST /login returns 401 Unauthorized and structured error JSON for invalid credentials.
    """
    payload = {
        "email": "admin@chronos.ai",
        "password": "wrongpassword",
    }
    response = client.post("/login", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED

    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "AuthenticationException"
    assert "Invalid email or password" in data["error"]["message"]
    assert data["error"]["success"] is False


def test_post_login_validation_error(client: TestClient) -> None:
    """
    Verifies POST /login returns 422 Unprocessable Entity for malformed input payloads.
    """
    payload = {
        "email": "missing-password-field",
    }
    response = client.post("/login", json=payload)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "ValidationError"
    assert "Input validation failed" in data["error"]["message"]


def test_get_me_endpoint_protected(client: TestClient) -> None:
    """
    Verifies GET /me resolves authenticated user credentials when providing a valid Bearer token.
    """
    # 1. Login to retrieve token
    login_payload = {
        "email": "admin@chronos.ai",
        "password": "supersecureadminpassword123",
    }
    login_response = client.post("/login", json=login_payload)
    assert login_response.status_code == status.HTTP_200_OK
    token = login_response.json()["access_token"]

    # 2. Query protected endpoint
    headers = {"Authorization": f"Bearer {token}"}
    me_response = client.get("/me", headers=headers)
    assert me_response.status_code == status.HTTP_200_OK

    me_data = me_response.json()
    assert me_data["email"] == "admin@chronos.ai"
    assert me_data["is_active"] is True
    assert "id" in me_data


def test_get_me_endpoint_unauthorized(client: TestClient) -> None:
    """
    Verifies GET /me returns 401 when no token or an invalid token is provided.
    """
    # No Auth Header
    response_no_auth = client.get("/me")
    assert (
        response_no_auth.status_code == status.HTTP_401_UNAUTHORIZED
    )  # FastAPI HTTPBearer returns 401 when missing header

    # Invalid Auth Header
    headers = {"Authorization": "Bearer invalid_or_expired_token"}
    response_bad_auth = client.get("/me", headers=headers)
    assert response_bad_auth.status_code == status.HTTP_401_UNAUTHORIZED

    data = response_bad_auth.json()
    assert "error" in data
    assert data["error"]["code"] == "AuthenticationException"
