import json
import logging
from typing import AsyncGenerator
from fastapi import APIRouter, Depends, status, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, UTC

from src.application.services.chat_service import ChatService
from src.application.services.generation_service import GenerationService
from src.application.services.memory_service import MemoryService
from src.application.services.prompt_service import PromptService
from src.application.services.retrieval_service import RetrievalService
from src.infrastructure.database import get_db_session
from src.infrastructure.repositories.conversation_repository import (
    SQLAlchemyConversationRepository,
)
from src.presentation.api.v1.endpoints.retrieval import get_retrieval_service
from src.presentation.schemas import (
    ChatRequest,
    ChatResponse,
    CitationResponse,
    ConversationDetailResponse,
    ConversationResponse,
    MessageResponse,
    DeleteResponse,
    ErrorResponse,
)

logger = logging.getLogger("chronos.presentation.chat")
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Dependency Providers
# ─────────────────────────────────────────────────────────────────────────────


def get_conversation_repository(
    session: AsyncSession = Depends(get_db_session),
) -> SQLAlchemyConversationRepository:
    return SQLAlchemyConversationRepository(session=session)


def get_memory_service(
    repo: SQLAlchemyConversationRepository = Depends(get_conversation_repository),
) -> MemoryService:
    return MemoryService(repo=repo)


def get_chat_service(
    retrieval: RetrievalService = Depends(get_retrieval_service),
    memory: MemoryService = Depends(get_memory_service),
) -> ChatService:
    return ChatService(
        retrieval_service=retrieval,
        prompt_service=PromptService(),
        generation_service=GenerationService(),
        memory_service=memory,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Malformed request"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
    summary="Synchronous RAG Chat Query",
    description=(
        "Executes a synchronous RAG query cycle. Retrieves context using hybrid search, "
        "builds prompts enforcing strict grounding, generates LLM answer, and saves user/assistant "
        "messages to SQLite conversation memory."
    ),
)
async def ask_rag(
    payload: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    try:
        result = await chat_service.chat(
            query=payload.message,
            conversation_id=payload.conversation_id,
            limit=payload.limit,
        )

        citations_response = [
            CitationResponse(
                document_id=c.document_id,
                filename=c.filename,
                page_number=c.page_number,
                text=c.text,
                score=c.score,
            )
            for c in result["citations"]
        ]

        return ChatResponse(
            conversation_id=result["conversation_id"],
            message_id=result["assistant_message_id"],
            role="assistant",
            content=result["content"],
            citations=citations_response,
            created_at=datetime.now(UTC),
        )
    except Exception as e:
        logger.error(f"Synchronous chat request failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat generation failed: {str(e)}",
        )


@router.post(
    "/chat/stream",
    status_code=status.HTTP_200_OK,
    summary="Streaming RAG Chat Query",
    description=(
        "Executes a streaming RAG query cycle. Yields server-sent events (SSE) containing "
        "initial metadata (citations, user message ID), token chunks, and final completion metadata. "
        "Saves conversation to SQLite upon successful completion."
    ),
)
async def ask_rag_stream(
    payload: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
) -> StreamingResponse:
    async def sse_event_generator() -> AsyncGenerator[str, None]:
        try:
            async for event in chat_service.chat_stream(
                query=payload.message,
                conversation_id=payload.conversation_id,
                limit=payload.limit,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            logger.error(f"Streaming event generation failed: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(sse_event_generator(), media_type="text/event-stream")


@router.get(
    "/chat/history",
    response_model=list[ConversationResponse],
    summary="List Conversation History Threads",
    description="Returns all persistent conversation threads sorted by updated_at descending.",
)
async def list_conversations(
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[ConversationResponse]:
    convos = await memory_service.list_conversations()
    return [
        ConversationResponse(
            id=c.id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in convos
    ]


@router.get(
    "/chat/history/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get Conversation Message History Detail",
    description="Returns a conversation details including all persistent messages and citations.",
)
async def get_conversation_detail(
    conversation_id: str,
    memory_service: MemoryService = Depends(get_memory_service),
) -> ConversationDetailResponse:
    convo = await memory_service._repo.get_conversation(conversation_id)
    if not convo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation thread '{conversation_id}' not found.",
        )

    messages = await memory_service.get_conversation_history(conversation_id)

    message_responses = [
        MessageResponse(
            id=m.id,
            role=m.role,
            content=m.content,
            citations=[
                CitationResponse(
                    document_id=c.document_id,
                    filename=c.filename,
                    page_number=c.page_number,
                    text=c.text,
                    score=c.score,
                )
                for c in m.citations
            ],
            created_at=m.created_at,
        )
        for m in messages
    ]

    return ConversationDetailResponse(
        id=convo.id,
        title=convo.title,
        messages=message_responses,
        created_at=convo.created_at,
        updated_at=convo.updated_at,
    )


@router.delete(
    "/chat/history/{conversation_id}",
    response_model=DeleteResponse,
    summary="Delete Conversation History Thread",
    description="Permanently deletes a conversation thread and all its messages.",
)
async def delete_conversation(
    conversation_id: str,
    memory_service: MemoryService = Depends(get_memory_service),
) -> DeleteResponse:
    success = await memory_service.delete_conversation(conversation_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' not found.",
        )

    return DeleteResponse(
        success=True,
        message=f"Conversation thread '{conversation_id}' and all messages have been deleted.",
        document_id=conversation_id,  # Map to required field from DeleteResponse DTO
    )
