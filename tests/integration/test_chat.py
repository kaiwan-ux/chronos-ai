import json
import pytest
from fastapi import status, Depends
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import AsyncMock, MagicMock

from src.main import app
from src.application.services.generation_service import GenerationService
from src.presentation.api.v1.endpoints.chat import get_chat_service
from src.infrastructure.repositories.conversation_repository import SQLAlchemyConversationRepository
from src.application.services.memory_service import MemoryService
from src.application.services.chat_service import ChatService
from src.application.services.prompt_service import PromptService
from src.infrastructure.database import get_db_session


# ─────────────────────────────────────────────────────────────────────────────
# Test Fixtures & Overrides
# ─────────────────────────────────────────────────────────────────────────────


class MockGenerationService(GenerationService):
    def __init__(self) -> None:
        pass

    async def generate(self, messages, **kwargs):
        return {
            "choices": [
                {
                    "message": {
                        "content": "Integrated grounding answer from clean architecture."
                    }
                }
            ]
        }

    async def generate_stream(self, messages, **kwargs):
        yield "Streamed "
        yield "response "
        yield "chunks."


@pytest.fixture(autouse=True)
def override_chat_dependencies():
    async def override_get_chat_service(
        session: AsyncSession = Depends(get_db_session)
    ) -> ChatService:
        # Mock retrieval to avoid actual Qdrant connection in integration tests
        mock_retrieval = MagicMock()
        mock_retrieval.search = AsyncMock(return_value=[
            {
                "chunk_id": "c-int-1",
                "document_id": "d-int-1",
                "filename": "specs.txt",
                "page_number": 1,
                "text": "Chronos AI integration test context text.",
                "score": 0.99,
                "rerank_score": 0.99,
            }
        ])

        repo = SQLAlchemyConversationRepository(session=session)
        memory = MemoryService(repo=repo)
        prompt = PromptService()
        gen = MockGenerationService()  # Use our mocked generator

        return ChatService(
            retrieval_service=mock_retrieval,
            prompt_service=prompt,
            generation_service=gen,
            memory_service=memory,
        )

    app.dependency_overrides[get_chat_service] = override_get_chat_service
    yield
    app.dependency_overrides.pop(get_chat_service, None)


# ─────────────────────────────────────────────────────────────────────────────
# Integration Route Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_ask_rag_sync_returns_200(client: TestClient) -> None:
    payload = {
        "message": "Explain clean architecture layers.",
        "limit": 3
    }
    resp = client.post("/chat", json=payload)
    assert resp.status_code == status.HTTP_200_OK

    data = resp.json()
    assert "conversation_id" in data
    assert "message_id" in data
    assert data["role"] == "assistant"
    assert data["content"] == "Integrated grounding answer from clean architecture."
    assert len(data["citations"]) == 1
    assert data["citations"][0]["filename"] == "specs.txt"


def test_ask_rag_stream_returns_sse_events(client: TestClient) -> None:
    payload = {
        "message": "Explain streaming.",
        "limit": 2
    }
    resp = client.post("/chat/stream", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    assert "text/event-stream" in resp.headers["content-type"]

    lines = resp.text.split("\n\n")
    events = []
    for line in lines:
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: "):]))

    assert len(events) >= 3
    # Metadata event first
    assert events[0]["type"] == "metadata"
    assert events[0]["conversation_id"] is not None
    assert events[0]["citations"][0]["filename"] == "specs.txt"

    # Content events
    content = "".join([e["content"] for e in events if e.get("type") == "content"])
    assert content == "Streamed response chunks."

    # Done event last
    assert events[-1]["type"] == "done"


def test_conversation_history_lifecycle(client: TestClient) -> None:
    # 1. Start a conversation
    payload = {"message": "Lifecycle test initial query."}
    resp = client.post("/chat", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    convo_id = resp.json()["conversation_id"]

    # 2. Add second message to same conversation
    payload2 = {"message": "Follow up query.", "conversation_id": convo_id}
    resp2 = client.post("/chat", json=payload2)
    assert resp2.status_code == status.HTTP_200_OK
    assert resp2.json()["conversation_id"] == convo_id

    # 3. Fetch conversation list
    list_resp = client.get("/chat/history")
    assert list_resp.status_code == status.HTTP_200_OK
    convos = list_resp.json()
    assert len(convos) > 0
    assert any(c["id"] == convo_id for c in convos)

    # 4. Fetch detail history
    detail_resp = client.get(f"/chat/history/{convo_id}")
    assert detail_resp.status_code == status.HTTP_200_OK
    detail = detail_resp.json()
    assert detail["id"] == convo_id
    assert len(detail["messages"]) == 4 # 2 user queries + 2 assistant answers
    assert detail["messages"][0]["role"] == "user"
    assert detail["messages"][1]["role"] == "assistant"

    # 5. Delete conversation
    del_resp = client.delete(f"/chat/history/{convo_id}")
    assert del_resp.status_code == status.HTTP_200_OK
    assert del_resp.json()["success"] is True

    # 6. Verify deleted (returns 404)
    verify_resp = client.get(f"/chat/history/{convo_id}")
    assert verify_resp.status_code == status.HTTP_404_NOT_FOUND
