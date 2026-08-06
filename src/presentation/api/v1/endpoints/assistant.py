import json
import logging
from typing import AsyncGenerator
from fastapi import APIRouter, Depends, status, HTTPException
from fastapi.responses import StreamingResponse
from datetime import datetime, UTC

from src.application.services.assistant_service import AssistantService
from src.application.services.generation_service import GenerationService
from src.application.services.memory_service import MemoryService
from src.application.services.prompt_service import PromptService
from src.application.services.retrieval_service import RetrievalService
from src.presentation.api.v1.endpoints.retrieval import get_retrieval_service
from src.presentation.api.v1.endpoints.chat import get_memory_service
from src.presentation.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    CitationResponse,
    ObservabilityMetadataResponse,
    ErrorResponse,
)

logger = logging.getLogger("chronos.presentation.assistant")
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Dependency Providers
# ─────────────────────────────────────────────────────────────────────────────


def get_assistant_service(
    retrieval: RetrievalService = Depends(get_retrieval_service),
    memory: MemoryService = Depends(get_memory_service),
) -> AssistantService:
    """
    Assemble and provide AssistantService agent with optional Graph RAG support.
    """
    try:
        from src.infrastructure.repositories.neo4j_repository import Neo4jGraphRepository
        from src.application.services.graph_query_service import GraphQueryService
        from src.presentation.api.v1.endpoints.documents import get_document_repository
        # Graph query service cannot be wired via Depends here since it needs a session;
        # we create it statelessly using the global neo4j_client singleton.
        # The document_repository session is not available here, so GraphQueryService
        # gets None for doc_repo — graph search works without chunk fetching fallback.
        graph_repo = Neo4jGraphRepository()
        graph_query_service = None  # lazy; GraphSearchTool handles None gracefully
    except Exception:
        graph_query_service = None

    return AssistantService(
        retrieval_service=retrieval,
        prompt_service=PromptService(),
        generation_service=GenerationService(),
        memory_service=memory,
        graph_query_service=graph_query_service,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.post(
    "/assistant/chat",
    response_model=AssistantChatResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Malformed request"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
    summary="Reasoning Agent Chat Query",
    description=(
        "Executes a reasoning agent RAG query using LangGraph. "
        "Intelligently classifies query, rewrites ambiguity, searches context, "
        "reflects on quality (with threshold checks & fallback LLM evaluation), "
        "retries on insufficiency, generates answer, and returns logs with observability metrics."
    ),
)
async def ask_agent(
    payload: AssistantChatRequest,
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> AssistantChatResponse:
    try:
        result = await assistant_service.chat(
            query=payload.message,
            conversation_id=payload.conversation_id,
            limit=payload.limit,
            strategy_override=payload.retrieval_strategy,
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

        obs = result["observability"]
        obs_response = ObservabilityMetadataResponse(
            node_order=obs["node_order"],
            latencies=obs["latencies"],
            retries=obs["retries"],
            reflection_count=obs["reflection_count"],
            total_latency=obs.get("total_latency"),
            retrieval_strategy=obs.get("retrieval_strategy", "auto"),
            graph_fallback_triggered=obs.get("graph_fallback_triggered", False),
        )

        return AssistantChatResponse(
            conversation_id=result["conversation_id"],
            message_id=result["assistant_message_id"],
            role="assistant",
            content=result["content"],
            citations=citations_response,
            created_at=datetime.now(UTC),
            observability=obs_response,
        )
    except Exception as e:
        logger.error(f"Reasoning agent chat request failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent generation failed: {str(e)}",
        )


@router.post(
    "/assistant/chat/stream",
    status_code=status.HTTP_200_OK,
    summary="Streaming Reasoning Agent Chat",
    description=(
        "Streaming event-stream response for reasoning agent. "
        "Yields citations/observability metadata event first, incremental tokens next, "
        "and final done metrics event upon completion."
    ),
)
async def ask_agent_stream(
    payload: AssistantChatRequest,
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> StreamingResponse:
    async def sse_event_generator() -> AsyncGenerator[str, None]:
        try:
            async for event in assistant_service.chat_stream(
                query=payload.message,
                conversation_id=payload.conversation_id,
                limit=payload.limit,
                strategy_override=payload.retrieval_strategy,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            logger.error(f"Reasoning agent stream event generation failed: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(sse_event_generator(), media_type="text/event-stream")
