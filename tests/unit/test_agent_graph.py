import pytest
from unittest.mock import AsyncMock, MagicMock
from src.application.graphs.workflow import create_agent_graph
from src.application.graphs.state import AgentState
from src.domain.entities import Citation, Message


# ─────────────────────────────────────────────────────────────────────────────
# Shared helpers
# ─────────────────────────────────────────────────────────────────────────────


def _make_state(**overrides) -> AgentState:
    base: AgentState = {
        "user_query": "What is Chronos?",
        "rewritten_query": "",
        "conversation_id": None,
        "limit": 5,
        "history": [],
        "classification": "simple",
        "sub_queries": [],
        "retrieved_chunks": [],
        "reflection_count": 0,
        "reflection_result": {},
        "prompt_messages": [],
        "generated_answer": "",
        "citations": [],
        "observability": {
            "node_order": [],
            "latencies": {},
            "retries": 0,
            "reflection_count": 0,
            "total_latency": 0.0,
        },
    }
    base.update(overrides)
    return base


def _build_graph(llm_content: str = "simple"):
    """Create a full graph with mocked services."""
    search_tool = MagicMock()
    search_tool.run = AsyncMock(return_value=[
        {"chunk_id": "c1", "document_id": "d1", "filename": "guide.pdf",
         "page_number": 5, "text": "Vector search fact.", "score": 0.85},
    ])

    history_tool = MagicMock()
    history_tool.run = AsyncMock(return_value=[
        Message(conversation_id="conv-1", role="user", content="Hi"),
        Message(conversation_id="conv-1", role="assistant", content="Hello"),
    ])

    citation_tool = MagicMock()
    citation_tool.run = MagicMock(return_value=[
        Citation(document_id="d1", filename="guide.pdf", page_number=5,
                 text="Vector search fact.", score=0.85)
    ])

    prompt_service = MagicMock()
    prompt_service.build_chat_messages = MagicMock(return_value=[
        {"role": "system", "content": "system"},
        {"role": "user", "content": "user query"},
    ])

    generation_service = MagicMock()
    generation_service.generate = AsyncMock(
        return_value={"choices": [{"message": {"content": llm_content}}]}
    )

    _, nodes = create_agent_graph(
        search_tool=search_tool,
        history_tool=history_tool,
        citation_tool=citation_tool,
        prompt_service=prompt_service,
        generation_service=generation_service,
    )
    return nodes, search_tool, generation_service


# ─────────────────────────────────────────────────────────────────────────────
# Query Classification Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_rule_based_classification_keywords_multi_step():
    """Rule-based classifier flags 'compare' keyword → multi_step without LLM call."""
    nodes, _, generation_service = _build_graph()
    state = _make_state(user_query="Compare Phase 2 and Phase 3 architectures.")

    update = await nodes["classify_and_rewrite"](state)
    assert update["classification"] == "multi_step"
    # LLM should NOT have been called for *classification* (rule-based matched first)
    # It may be called for sub-query generation — verify no classify prompt was sent
    for call_args in generation_service.generate.call_args_list:
        content = call_args[1].get("messages", call_args[0][0] if call_args[0] else [])
        for msg in content:
            assert "classify whether" not in msg.get("content", "").lower(), \
                "LLM classify prompt should not be sent when keywords match rule-based classifier"


@pytest.mark.anyio
async def test_rule_based_classification_simple_keyword():
    """Rule-based classifier flags 'summarize' keyword → multi_step without LLM call."""
    nodes, _, generation_service = _build_graph()
    state = _make_state(user_query="Summarize the ingestion pipeline.")

    update = await nodes["classify_and_rewrite"](state)
    assert update["classification"] == "multi_step"
    # LLM may be called for sub-query generation — but not for classification
    for call_args in generation_service.generate.call_args_list:
        content = call_args[1].get("messages", call_args[0][0] if call_args[0] else [])
        for msg in content:
            assert "classify whether" not in msg.get("content", "").lower(), \
                "LLM classify prompt should not be sent when keywords match rule-based classifier"


@pytest.mark.anyio
async def test_llm_classification_fallback_for_simple():
    """LLM fallback is invoked when no keywords found, result = simple."""
    nodes, _, generation_service = _build_graph(llm_content="simple")
    state = _make_state(user_query="What is Chronos?")

    update = await nodes["classify_and_rewrite"](state)
    assert update["classification"] == "simple"
    # LLM WAS called this time (no keyword match)
    generation_service.generate.assert_called()


# ─────────────────────────────────────────────────────────────────────────────
# Retrieval Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_simple_retrieval_calls_search_once():
    """Simple classification runs a single search call."""
    nodes, search_tool, _ = _build_graph()
    state = _make_state(
        user_query="What is Chronos?",
        rewritten_query="Chronos AI enterprise platform",
        classification="simple",
    )

    update = await nodes["retrieve"](state)
    assert len(update["retrieved_chunks"]) == 1
    search_tool.run.assert_called_once()


@pytest.mark.anyio
async def test_multi_step_retrieval_merges_and_deduplicates():
    """Multi-step retrieval deduplicates overlapping chunks across sub-queries."""
    nodes, search_tool, _ = _build_graph()

    # First call returns c1 + c2; second call returns c2 + c3 (c2 is duplicate)
    search_tool.run = AsyncMock(side_effect=[
        [{"chunk_id": "c1", "text": "fact1", "score": 0.9},
         {"chunk_id": "c2", "text": "fact2", "score": 0.8}],
        [{"chunk_id": "c2", "text": "fact2", "score": 0.8},
         {"chunk_id": "c3", "text": "fact3", "score": 0.7}],
    ])

    state = _make_state(
        classification="multi_step",
        sub_queries=["sub-q-1", "sub-q-2"],
    )

    update = await nodes["retrieve"](state)
    chunks = update["retrieved_chunks"]
    ids = [c["chunk_id"] for c in chunks]

    assert len(chunks) == 3
    assert ids.count("c2") == 1  # deduplicated
    assert "c1" in ids and "c2" in ids and "c3" in ids


# ─────────────────────────────────────────────────────────────────────────────
# Reflection Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_reflection_sufficient_when_score_ok():
    """No LLM call when chunks exist with score >= threshold."""
    nodes, _, generation_service = _build_graph()
    state = _make_state(
        retrieved_chunks=[
            {"chunk_id": "c1", "text": "good fact", "score": 0.9},
            {"chunk_id": "c2", "text": "another good fact", "score": 0.85},
            {"chunk_id": "c3", "text": "more good fact", "score": 0.75},
        ],
        limit=5,
    )

    update = await nodes["reflect"](state)
    assert update["reflection_result"]["sufficient"] is True
    # LLM reflection was NOT triggered
    generation_service.generate.assert_not_called()


@pytest.mark.anyio
async def test_reflection_insufficient_low_score_calls_llm():
    """LLM reflection is invoked when score threshold check fails."""
    nodes, _, generation_service = _build_graph(
        llm_content="INSUFFICIENT: missing key implementation details"
    )
    state = _make_state(
        retrieved_chunks=[{"chunk_id": "c1", "text": "vague result", "score": 0.2}],
        reflection_count=0,
        limit=5,
    )

    update = await nodes["reflect"](state)
    assert update["reflection_result"]["sufficient"] is False
    assert "INSUFFICIENT" in update["reflection_result"]["reason"]
    generation_service.generate.assert_called()


@pytest.mark.anyio
async def test_reflection_no_chunks_marks_insufficient():
    """Empty retrieved chunks always marks context as insufficient."""
    nodes, _, generation_service = _build_graph(llm_content="INSUFFICIENT: no context")
    state = _make_state(retrieved_chunks=[], limit=5)

    update = await nodes["reflect"](state)
    assert update["reflection_result"]["sufficient"] is False


# ─────────────────────────────────────────────────────────────────────────────
# Observability Tests
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_observability_node_order_and_latencies():
    """Each node appends its name to node_order and records a latency entry."""
    nodes, _, _ = _build_graph()
    state = _make_state(conversation_id="conv-1")

    # Run two nodes
    state.update(await nodes["load_history"](state))
    state.update(await nodes["classify_and_rewrite"](state))

    obs = state["observability"]
    assert "load_history" in obs["node_order"]
    assert "classify_and_rewrite" in obs["node_order"]
    assert "load_history" in obs["latencies"]
    assert isinstance(obs["latencies"]["load_history"], float)
    assert obs["latencies"]["load_history"] >= 0.0


@pytest.mark.anyio
async def test_reflection_retry_increments_counters():
    """reflection_count and retries are incremented correctly."""
    nodes, _, generation_service = _build_graph(llm_content="INSUFFICIENT: retry needed")
    state = _make_state(
        retrieved_chunks=[{"chunk_id": "c1", "text": "low", "score": 0.1}],
        reflection_count=0,
        limit=5,
    )

    update = await nodes["reflect"](state)
    obs = update["observability"]
    assert obs["reflection_count"] == 1
    assert obs["retries"] == 1
