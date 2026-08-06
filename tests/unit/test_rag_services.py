import pytest
import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional
from datetime import datetime, UTC
from unittest.mock import AsyncMock, MagicMock

from src.application.services.prompt_service import PromptService
from src.application.services.generation_service import GenerationService
from src.application.services.memory_service import MemoryService
from src.application.services.chat_service import ChatService
from src.domain.entities import Conversation, Message, Citation
from src.domain.repositories.conversation_repository import ConversationRepository


# ─────────────────────────────────────────────────────────────────────────────
# Mocks & Test Doubles
# ─────────────────────────────────────────────────────────────────────────────


class MockConversationRepository(ConversationRepository):
    def __init__(self) -> None:
        self.conversations: Dict[str, Conversation] = {}
        self.messages: Dict[str, List[Message]] = {}

    async def save_conversation(self, conversation: Conversation) -> Conversation:
        self.conversations[conversation.id] = conversation
        return conversation

    async def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        return self.conversations.get(conversation_id)

    async def list_conversations(self, limit: int = 100) -> List[Conversation]:
        convos = list(self.conversations.values())
        convos.sort(key=lambda x: x.updated_at, reverse=True)
        return convos[:limit]

    async def delete_conversation(self, conversation_id: str) -> bool:
        if conversation_id in self.conversations:
            del self.conversations[conversation_id]
            self.messages.pop(conversation_id, None)
            return True
        return False

    async def save_message(self, message: Message) -> Message:
        convo_id = message.conversation_id
        if convo_id not in self.messages:
            self.messages[convo_id] = []
        self.messages[convo_id].append(message)
        return message

    async def get_messages(self, conversation_id: str) -> List[Message]:
        return self.messages.get(conversation_id, [])


class MockRetrievalService:
    async def search(self, query: str, limit: int = 5, filter_document_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return [
            {
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "filename": "guide.pdf",
                "page_number": 12,
                "text": "The hybrid retrieval model fuses vector search and lexical search.",
                "score": 0.95,
                "rerank_score": 0.98,
            }
        ]


# ─────────────────────────────────────────────────────────────────────────────
# PromptService Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_prompt_service_builds_correct_structure():
    service = PromptService()
    chunks = [
        {"filename": "guide.pdf", "page_number": 2, "text": "Chronos AI is designed using clean architecture."}
    ]
    query = "What is Chronos AI?"
    history = [
        Message(conversation_id="c-1", role="user", content="Hello"),
        Message(conversation_id="c-1", role="assistant", content="Hi! How can I help you?"),
    ]

    messages = service.build_chat_messages(query=query, context_chunks=chunks, history=history)

    assert len(messages) == 4
    assert messages[0]["role"] == "system"
    assert "Chronos AI is designed using clean architecture." in messages[0]["content"]
    assert "I cannot find the answer based on the provided documents." in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "Hello"
    assert messages[2]["role"] == "assistant"
    assert messages[2]["content"] == "Hi! How can I help you?"
    assert messages[3]["role"] == "user"
    assert messages[3]["content"] == query


# ─────────────────────────────────────────────────────────────────────────────
# GenerationService Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_generation_service_generate_sync():
    mock_client = MagicMock()
    mock_client.completions = AsyncMock(return_value={"choices": [{"message": {"content": "Test response"}}]})

    service = GenerationService(client=mock_client)
    res = await service.generate(messages=[{"role": "user", "content": "Hi"}])

    assert res["choices"][0]["message"]["content"] == "Test response"
    mock_client.completions.assert_called_once()


@pytest.mark.anyio
async def test_generation_service_generate_stream():
    mock_client = MagicMock()
    async def sample_generator(*args, **kwargs):
        yield "Chunk1 "
        yield "Chunk2"

    mock_client.completions_stream = sample_generator

    service = GenerationService(client=mock_client)
    chunks = []
    async for chunk in service.generate_stream(messages=[{"role": "user", "content": "Hi"}]):
        chunks.append(chunk)

    assert chunks == ["Chunk1 ", "Chunk2"]


# ─────────────────────────────────────────────────────────────────────────────
# MemoryService Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_memory_service_creates_conversation_with_dynamic_title():
    repo = MockConversationRepository()
    service = MemoryService(repo=repo)

    convo = await service.get_or_create_conversation(
        conversation_id=None,
        first_message_text="This is a very long message that should be summarized as a title for our chat history.",
    )

    assert convo.id is not None
    assert len(convo.title) <= 48  # 45 chars + "..."
    assert convo.title == "This is a very long message that should be su..."

    # Retrieve again
    retrieved = await service.get_or_create_conversation(conversation_id=convo.id)
    assert retrieved.id == convo.id
    assert retrieved.title == convo.title


@pytest.mark.anyio
async def test_memory_service_saves_and_lists_messages():
    repo = MockConversationRepository()
    service = MemoryService(repo=repo)

    convo = await service.get_or_create_conversation(first_message_text="Hello")
    msg1 = Message(conversation_id=convo.id, role="user", content="Hi")
    await service.save_message(msg1)

    msg2 = Message(conversation_id=convo.id, role="assistant", content="Howdy")
    await service.save_message(msg2)

    history = await service.get_conversation_history(convo.id)
    assert len(history) == 2
    assert history[0].role == "user"
    assert history[1].role == "assistant"


# ─────────────────────────────────────────────────────────────────────────────
# ChatService Orchestration Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_chat_service_sync_flow():
    repo = MockConversationRepository()
    memory_svc = MemoryService(repo=repo)
    retrieval_svc = MockRetrievalService()
    prompt_svc = PromptService()

    mock_client = MagicMock()
    mock_client.completions = AsyncMock(return_value={"choices": [{"message": {"content": "Answer based on Guide"}}]})
    gen_svc = GenerationService(client=mock_client)

    chat_svc = ChatService(
        retrieval_service=retrieval_svc,
        prompt_service=prompt_svc,
        generation_service=gen_svc,
        memory_service=memory_svc,
    )

    result = await chat_svc.chat(query="How does hybrid retrieval work?", limit=2)

    assert result["conversation_id"] is not None
    assert result["content"] == "Answer based on Guide"
    assert len(result["citations"]) == 1
    assert result["citations"][0].filename == "guide.pdf"

    # Verify messages are saved in database
    history = await memory_svc.get_conversation_history(result["conversation_id"])
    assert len(history) == 2
    assert history[0].role == "user"
    assert history[0].content == "How does hybrid retrieval work?"
    assert history[1].role == "assistant"
    assert history[1].content == "Answer based on Guide"
    assert history[1].citations[0].filename == "guide.pdf"


@pytest.mark.anyio
async def test_chat_service_stream_flow():
    repo = MockConversationRepository()
    memory_svc = MemoryService(repo=repo)
    retrieval_svc = MockRetrievalService()
    prompt_svc = PromptService()

    mock_client = MagicMock()
    async def sample_generator(*args, **kwargs):
        yield "Streaming "
        yield "answer"
    mock_client.completions_stream = sample_generator
    gen_svc = GenerationService(client=mock_client)

    chat_svc = ChatService(
        retrieval_service=retrieval_svc,
        prompt_service=prompt_svc,
        generation_service=gen_svc,
        memory_service=memory_svc,
    )

    events = []
    async for event in chat_svc.chat_stream(query="How does hybrid retrieval work?", limit=2):
        events.append(event)

    # First event should be metadata
    assert events[0]["type"] == "metadata"
    assert events[0]["conversation_id"] is not None
    assert len(events[0]["citations"]) == 1
    assert events[0]["citations"][0]["filename"] == "guide.pdf"

    # Content events
    assert events[1] == {"type": "content", "content": "Streaming "}
    assert events[2] == {"type": "content", "content": "answer"}

    # Done event
    assert events[3]["type"] == "done"

    convo_id = events[0]["conversation_id"]

    # Verify messages saved
    history = await memory_svc.get_conversation_history(convo_id)
    assert len(history) == 2
    assert history[0].content == "How does hybrid retrieval work?"
    assert history[1].content == "Streaming answer"
    assert history[1].citations[0].filename == "guide.pdf"
