import logging
import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional
from src.application.services.generation_service import GenerationService
from src.application.services.memory_service import MemoryService
from src.application.services.prompt_service import PromptService
from src.application.services.retrieval_service import RetrievalService
from src.domain.entities import Citation, Message

logger = logging.getLogger("chronos.application.chat_service")


class ChatService:
    """
    Orchestration service coordinating RAG components:
    Retrieval, memory loading, prompt construction, LLM generation, and memory storage.
    """

    def __init__(
        self,
        retrieval_service: RetrievalService,
        prompt_service: PromptService,
        generation_service: GenerationService,
        memory_service: MemoryService,
    ) -> None:
        self._retrieval_service = retrieval_service
        self._prompt_service = prompt_service
        self._generation_service = generation_service
        self._memory_service = memory_service

    async def chat(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        limit: int = 12,  # Increased to 12 for more comprehensive context
    ) -> Dict[str, Any]:
        """
        Executes a synchronous RAG query cycle:
          1. Retrieve context chunks from the vector store (increased limit for better quality)
          2. Pair chunks to domain Citations
          3. Retrieve/Create conversation thread
          4. Load conversation history
          5. Build prompt messages
          6. Generate answer from LLM
          7. Save User and Assistant messages to memory
          8. Return answer with citations
        """
        # 1. Retrieve relevant chunks with better limit
        chunks = await self._retrieval_service.search(query=query, limit=limit)

        # 2. Map chunks to domain Citations
        citations = []
        for c in chunks:
            citations.append(
                Citation(
                    document_id=c.get("document_id", ""),
                    filename=c.get("filename", "Unknown"),
                    page_number=c.get("page_number", 1),
                    text=c.get("text", ""),
                    score=c.get("rerank_score") or c.get("score") or 0.0,
                )
            )

        # 3. Retrieve/Create Conversation Thread
        conversation = await self._memory_service.get_or_create_conversation(
            conversation_id=conversation_id,
            first_message_text=query,
        )

        # 4. Load history
        history = await self._memory_service.get_conversation_history(conversation.id)

        # 5. Save user message to database immediately
        user_message_id = str(uuid.uuid4())
        user_message = Message(
            id=user_message_id,
            conversation_id=conversation.id,
            role="user",
            content=query,
            citations=[],
        )
        await self._memory_service.save_message(user_message)

        # 6. Build prompt messages (include history *before* this user message was added to avoid duplicates)
        messages_payload = self._prompt_service.build_chat_messages(
            query=query,
            context_chunks=chunks,
            history=history,
        )

        # 7. Generate response from LLM
        response_data = await self._generation_service.generate(messages=messages_payload)
        choices = response_data.get("choices", [{}])
        assistant_content = choices[0].get("message", {}).get("content", "")

        # 8. Save assistant response to database
        assistant_message_id = str(uuid.uuid4())
        assistant_message = Message(
            id=assistant_message_id,
            conversation_id=conversation.id,
            role="assistant",
            content=assistant_content,
            citations=citations,
        )
        await self._memory_service.save_message(assistant_message)

        return {
            "conversation_id": conversation.id,
            "user_message_id": user_message_id,
            "assistant_message_id": assistant_message_id,
            "role": "assistant",
            "content": assistant_content,
            "citations": citations,
        }

    async def chat_stream(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        limit: int = 12,  # Increased to 12 for more comprehensive context
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Executes a streaming RAG query cycle.
        Yields dicts representing SSE events containing content chunks.
        Saves user and assistant messages to database once streaming completes.
        """
        # 1. Retrieve relevant chunks with better limit
        chunks = await self._retrieval_service.search(query=query, limit=limit)

        # 2. Map chunks to domain Citations
        citations = []
        for c in chunks:
            citations.append(
                Citation(
                    document_id=c.get("document_id", ""),
                    filename=c.get("filename", "Unknown"),
                    page_number=c.get("page_number", 1),
                    text=c.get("text", ""),
                    score=c.get("rerank_score") or c.get("score") or 0.0,
                )
            )

        # 3. Retrieve/Create Conversation Thread
        conversation = await self._memory_service.get_or_create_conversation(
            conversation_id=conversation_id,
            first_message_text=query,
        )

        # 4. Load history
        history = await self._memory_service.get_conversation_history(conversation.id)

        # 5. Save user message to database
        user_message_id = str(uuid.uuid4())
        user_message = Message(
            id=user_message_id,
            conversation_id=conversation.id,
            role="user",
            content=query,
            citations=[],
        )
        await self._memory_service.save_message(user_message)

        # 6. Build prompt messages
        messages_payload = self._prompt_service.build_chat_messages(
            query=query,
            context_chunks=chunks,
            history=history,
        )

        # Yield metadata event (citations & message IDs) initially
        yield {
            "type": "metadata",
            "conversation_id": conversation.id,
            "user_message_id": user_message_id,
            "assistant_message_id": None,  # Will be assigned upon completion
            "citations": [
                {
                    "document_id": cit.document_id,
                    "filename": cit.filename,
                    "page_number": cit.page_number,
                    "text": cit.text,
                    "score": cit.score,
                }
                for cit in citations
            ],
        }

        # 7. Stream token generation
        assistant_content = ""
        try:
            async for token in self._generation_service.generate_stream(messages=messages_payload):
                assistant_content += token
                yield {"type": "content", "content": token}
        except Exception as e:
            logger.error(f"Streaming token generation failed mid-stream: {e}")
            yield {"type": "error", "message": str(e)}
            raise e

        # 8. Save final assistant response to database
        assistant_message_id = str(uuid.uuid4())
        assistant_message = Message(
            id=assistant_message_id,
            conversation_id=conversation.id,
            role="assistant",
            content=assistant_content,
            citations=citations,
        )
        await self._memory_service.save_message(assistant_message)

        # Yield final completion metadata event
        yield {
            "type": "done",
            "conversation_id": conversation.id,
            "assistant_message_id": assistant_message_id,
        }
