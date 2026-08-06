"""
Pytest Configuration — Shared Fixtures

Provides synchronous and asynchronous test clients wired against
a fresh in-memory SQLite database for each test session.
The production database is never touched during testing.
"""

import os
from collections.abc import AsyncGenerator, Generator

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

# ── Force test environment before importing application code ─────────────────
os.environ["APP_ENV"] = "testing"
os.environ["DEBUG"] = "true"
# In-memory SQLite — isolated, fast, never persists between runs
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
# Phase 7 — disable MLflow and keep Prometheus enabled for tests
os.environ["MLFLOW_ENABLED"] = "false"
os.environ["PROMETHEUS_ENABLED"] = "true"
os.environ["EVAL_ENABLED"] = "true"

from src.main import app  # noqa: E402


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Declare asyncio as the async backend for pytest-asyncio."""
    return "asyncio"


@pytest.fixture(scope="session")
def client() -> Generator[TestClient, None, None]:
    """
    Session-scoped synchronous test client.
    The app's lifespan runs once — creating in-memory DB tables.
    All tests share the same DB state within the session.
    """
    with TestClient(app) as c:
        yield c


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Per-test async HTTP client for testing async middleware."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
