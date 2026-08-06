import logging
import re
import time
import uuid
from typing import Any, AsyncGenerator, Callable, Dict, Optional
from src.application.graphs.workflow import create_agent_graph
from src.application.graphs.state import AgentState
from src.application.services.generation_service import GenerationService
from src.application.services.memory_service import MemoryService
from src.application.services.prompt_service import PromptService
from src.application.services.retrieval_service import RetrievalService
from src.application.services.tool_services import (
    CitationLookupTool,
    DocumentSearchTool,
    HistoryLookupTool,
    GraphSearchTool,
)
from src.core.metrics import (
    AGENT_GRAPH_FALLBACK_TOTAL,
    AGENT_NODE_LATENCY_SECONDS,
    AGENT_REFLECTION_RETRIES_TOTAL,
    AGENT_REQUESTS_TOTAL,
    AGENT_WORKFLOW_LATENCY_SECONDS,
)
from src.domain.entities import Message

logger = logging.getLogger("chronos.application.assistant_service")


class AssistantService:
    """
    Application service managing the LangGraph agent execution.
    Handles graph orchestration, observability metrics compilation,
    streaming outputs, and database persistence.
    """

    _CASUAL_QUERY = re.compile(
        r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|"
        r"how\s+are\s+you|thanks|thank\s+you|who\s+are\s+you)[!?.\s]*$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        retrieval_service: RetrievalService,
        prompt_service: PromptService,
        generation_service: GenerationService,
        memory_service: MemoryService,
        graph_query_service: Optional[Any] = None,
    ) -> None:
        self._prompt_service = prompt_service
        self._generation_service = generation_service
        self._memory_service = memory_service

        # Standalone reusable tool services
        self._search_tool = DocumentSearchTool(retrieval_service)
        self._history_tool = HistoryLookupTool(memory_service)
        self._citation_tool = CitationLookupTool()
        self._graph_search_tool = GraphSearchTool(graph_query_service) if graph_query_service else None

        # Build compiled LangGraph + get direct node function references
        self._graph, self._nodes = create_agent_graph(
            search_tool=self._search_tool,
            history_tool=self._history_tool,
            citation_tool=self._citation_tool,
            prompt_service=self._prompt_service,
            generation_service=self._generation_service,
            graph_search_tool=self._graph_search_tool,
        )

    def _initial_state(
        self, query: str, conversation_id: Optional[str], limit: int, strategy_override: str = "auto"
    ) -> AgentState:
        return {
            "user_query": query,
            "rewritten_query": "",
            "conversation_id": conversation_id,
            "limit": limit,
            "history": [],
            "classification": "simple",
            "sub_queries": [],
            "retrieved_chunks": [],
            "reflection_count": 0,
            "reflection_result": {},
            "prompt_messages": [],
            "generated_answer": "",
            "citations": [],
            "retrieval_strategy": "auto",
            "strategy_override": strategy_override,
            "observability": {
                "node_order": [],
                "latencies": {},
                "retries": 0,
                "reflection_count": 0,
                "total_latency": 0.0,
                "retrieval_strategy": "auto",
                "graph_fallback_triggered": False,
            },
        }

    def _is_casual_query(self, query: str) -> bool:
        return bool(self._CASUAL_QUERY.fullmatch(query))

    async def _run_planning(self, state: AgentState) -> AgentState:
        """
        Runs all reasoning nodes up to (but not including) generate_answer.
        Handles the reflection retry loop inline.
        """
        n = self._nodes
        # Interactive requests use deterministic classification/reflection to
        # avoid several serial LLM round trips before answer streaming begins.
        state["_latency_optimized"] = True

        state.update(await n["load_history"](state))
        state.update(await n["classify_and_rewrite"](state))
        state.update(await n["select_retrieval_strategy"](state))
        state.update(await n["retrieve"](state))
        state.update(await n["reflect"](state))

        return state

    async def chat(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        limit: int = 8,  # Increased from 5 for better context quality
        strategy_override: str = "auto",
    ) -> Dict[str, Any]:
        """Synchronous RAG reasoning cycle with observability metadata."""
        start = time.perf_counter()
        state = self._initial_state(query, conversation_id, limit, strategy_override)

        if self._is_casual_query(query):
            state.update(await self._nodes["load_history"](state))
            prompt_messages = self._prompt_service.build_conversation_messages(
                query=query, history=state["history"]
            )
            response = await self._generation_service.generate(messages=prompt_messages)
            state["generated_answer"] = response["choices"][0]["message"]["content"]
            state["citations"] = []
            state["observability"]["node_order"].append("conversational_fast_path")
            state["observability"]["retrieval_strategy"] = "none"
        else:
            state = await self._run_planning(state)
            state.update(await self._nodes["generate_answer"](state))
        state["observability"]["total_latency"] = time.perf_counter() - start

        # ── Phase 7: Instrument agent metrics ────────────────────────────
        obs = state["observability"]
        AGENT_WORKFLOW_LATENCY_SECONDS.observe(obs["total_latency"])
        AGENT_REQUESTS_TOTAL.labels(status="success").inc()
        if obs.get("retries", 0) > 0:
            AGENT_REFLECTION_RETRIES_TOTAL.inc(obs["retries"])
        if obs.get("graph_fallback_triggered"):
            AGENT_GRAPH_FALLBACK_TOTAL.inc()
        for node_name, lat in obs.get("latencies", {}).items():
            AGENT_NODE_LATENCY_SECONDS.labels(node_name=node_name).observe(lat)
        # ─────────────────────────────────────────────────────────────────

        conversation = await self._memory_service.get_or_create_conversation(
            conversation_id=conversation_id,
            first_message_text=query,
        )

        user_msg_id = str(uuid.uuid4())
        await self._memory_service.save_message(
            Message(id=user_msg_id, conversation_id=conversation.id,
                    role="user", content=query, citations=[])
        )

        asst_msg_id = str(uuid.uuid4())
        await self._memory_service.save_message(
            Message(id=asst_msg_id, conversation_id=conversation.id,
                    role="assistant", content=state["generated_answer"],
                    citations=state["citations"])
        )

        return {
            "conversation_id": conversation.id,
            "user_message_id": user_msg_id,
            "assistant_message_id": asst_msg_id,
            "role": "assistant",
            "content": state["generated_answer"],
            "citations": state["citations"],
            "observability": state["observability"],
        }

    async def chat_stream(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        limit: int = 8,  # Increased from 5 for better context quality
        strategy_override: str = "auto",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Streaming RAG reasoning cycle: yields metadata → tokens → done."""
        start = time.perf_counter()
        state = self._initial_state(query, conversation_id, limit, strategy_override)

        if self._is_casual_query(query):
            state.update(await self._nodes["load_history"](state))
            state["observability"]["node_order"].append("conversational_fast_path")
            state["observability"]["retrieval_strategy"] = "none"
            citations = []
            prompt_messages = self._prompt_service.build_conversation_messages(
                query=query, history=state["history"]
            )
        else:
            state = await self._run_planning(state)
            citations = self._citation_tool.run(state["retrieved_chunks"])
            prompt_messages = self._prompt_service.build_chat_messages(
                query=query,
                context_chunks=state["retrieved_chunks"],
                history=state["history"],
            )
        state["citations"] = citations

        conversation = await self._memory_service.get_or_create_conversation(
            conversation_id=conversation_id,
            first_message_text=query,
        )

        user_msg_id = str(uuid.uuid4())
        await self._memory_service.save_message(
            Message(id=user_msg_id, conversation_id=conversation.id,
                    role="user", content=query, citations=[])
        )

        # Yield initial metadata event
        yield {
            "type": "metadata",
            "conversation_id": conversation.id,
            "user_message_id": user_msg_id,
            "assistant_message_id": None,
            "citations": [
                {"document_id": c.document_id, "filename": c.filename,
                 "page_number": c.page_number, "text": c.text, "score": c.score}
                for c in citations
            ],
            "observability": {
                "node_order": state["observability"]["node_order"],
                "latencies": state["observability"]["latencies"],
                "retries": state["observability"]["retries"],
                "reflection_count": state["observability"]["reflection_count"],
                "retrieval_strategy": state["observability"].get("retrieval_strategy", "auto"),
                "graph_fallback_triggered": state["observability"].get("graph_fallback_triggered", False),
            },
        }

        # Stream tokens
        assistant_content = ""
        try:
            async for token in self._generation_service.generate_stream(messages=prompt_messages):
                assistant_content += token
                yield {"type": "token", "text": token}
        except Exception as e:
            logger.error(f"AssistantService stream error: {e}")
            error_msg = str(e)
            if "Connection" in error_msg or "refused" in error_msg or "connect" in error_msg.lower():
                assistant_content = "The AI language model is not available. Please ensure the LLM server (vLLM or OpenAI-compatible) is running and configured in .env (LLM_API_URL)."
            else:
                assistant_content = f"Generation failed: {error_msg}"
            yield {"type": "token", "text": assistant_content}
            yield {"type": "error", "message": error_msg}

        total_latency = time.perf_counter() - start
        state["observability"]["total_latency"] = total_latency

        # ── Phase 7: Instrument agent metrics (stream path) ──────────────
        obs = state["observability"]
        AGENT_WORKFLOW_LATENCY_SECONDS.observe(total_latency)
        AGENT_REQUESTS_TOTAL.labels(status="success").inc()
        if obs.get("retries", 0) > 0:
            AGENT_REFLECTION_RETRIES_TOTAL.inc(obs["retries"])
        if obs.get("graph_fallback_triggered"):
            AGENT_GRAPH_FALLBACK_TOTAL.inc()
        for node_name, lat in obs.get("latencies", {}).items():
            AGENT_NODE_LATENCY_SECONDS.labels(node_name=node_name).observe(lat)
        # ─────────────────────────────────────────────────────────────────

        asst_msg_id = str(uuid.uuid4())
        await self._memory_service.save_message(
            Message(id=asst_msg_id, conversation_id=conversation.id,
                    role="assistant", content=assistant_content, citations=citations)
        )

        yield {
            "type": "done",
            "conversation_id": conversation.id,
            "assistant_message_id": asst_msg_id,
            "observability": {
                "node_order": state["observability"]["node_order"],
                "latencies": state["observability"]["latencies"],
                "retries": state["observability"]["retries"],
                "reflection_count": state["observability"]["reflection_count"],
                "total_latency": total_latency,
                "retrieval_strategy": state["observability"].get("retrieval_strategy", "auto"),
                "graph_fallback_triggered": state["observability"].get("graph_fallback_triggered", False),
            },
        }
