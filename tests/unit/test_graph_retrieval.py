"""
Unit tests for Phase 6 — Graph-augmented retrieve node.
Tests hybrid, graph, combined strategies and the graph → hybrid fallback.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock


def _make_chunk(chunk_id: str, score: float = 0.9) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "doc-001",
        "score": score,
        "text": f"Sample text for chunk {chunk_id}",
        "page_number": 1,
        "chunk_index": 0,
        "word_count": 5,
        "filename": "test.pdf",
        "file_type": "pdf",
        "rerank_score": score,
        "dense_score": score,
        "bm25_score": 0.0,
    }


def _make_state(strategy: str, override: str = "auto"):
    return {
        "user_query": "test query",
        "rewritten_query": "test query",
        "classification": "simple",
        "sub_queries": [],
        "limit": 5,
        "retrieval_strategy": strategy,
        "strategy_override": override,
        "history": [],
        "observability": {
            "node_order": [],
            "latencies": {},
            "retries": 0,
            "reflection_count": 0,
            "total_latency": 0.0,
            "retrieval_strategy": strategy,
            "graph_fallback_triggered": False,
        },
    }


def _build_retrieve_node(search_tool_mock, graph_tool_mock=None):
    from src.application.graphs.workflow import create_agent_graph
    _, nodes = create_agent_graph(
        search_tool=search_tool_mock,
        history_tool=MagicMock(),
        citation_tool=MagicMock(),
        prompt_service=MagicMock(),
        generation_service=MagicMock(),
        graph_search_tool=graph_tool_mock,
    )
    return nodes["retrieve"]


@pytest.mark.asyncio
async def test_hybrid_strategy_calls_only_search_tool():
    """strategy=hybrid → only search_tool.run() called, graph_search_tool not touched."""
    search_tool = MagicMock()
    search_tool.run = AsyncMock(return_value=[_make_chunk("c1"), _make_chunk("c2")])
    graph_tool = MagicMock()
    graph_tool.run = AsyncMock(return_value=[])

    retrieve = _build_retrieve_node(search_tool, graph_tool)
    state = _make_state("hybrid")
    result = await retrieve(state)

    search_tool.run.assert_called_once()
    graph_tool.run.assert_not_called()
    assert len(result["retrieved_chunks"]) == 2


@pytest.mark.asyncio
async def test_graph_strategy_with_sufficient_results_no_fallback():
    """strategy=graph, graph returns ≥ threshold → hybrid NOT called."""
    search_tool = MagicMock()
    search_tool.run = AsyncMock(return_value=[])
    graph_tool = MagicMock()
    # Return 3 chunks — above default threshold of 2
    graph_tool.run = AsyncMock(return_value=[
        _make_chunk("g1"), _make_chunk("g2"), _make_chunk("g3")
    ])

    retrieve = _build_retrieve_node(search_tool, graph_tool)
    state = _make_state("graph")
    result = await retrieve(state)

    graph_tool.run.assert_called_once()
    search_tool.run.assert_not_called()
    assert result["observability"].get("graph_fallback_triggered") is False


@pytest.mark.asyncio
async def test_graph_strategy_with_insufficient_results_triggers_fallback():
    """strategy=graph, graph returns < threshold → hybrid called as fallback."""
    search_tool = MagicMock()
    search_tool.run = AsyncMock(return_value=[_make_chunk("h1"), _make_chunk("h2")])
    graph_tool = MagicMock()
    # Only 1 chunk — below threshold of 2
    graph_tool.run = AsyncMock(return_value=[_make_chunk("g1", score=0.95)])

    retrieve = _build_retrieve_node(search_tool, graph_tool)
    state = _make_state("graph")
    result = await retrieve(state)

    graph_tool.run.assert_called_once()
    search_tool.run.assert_called_once()
    assert result["observability"].get("graph_fallback_triggered") is True
    # Combined deduplicated results
    chunk_ids = [c["chunk_id"] for c in result["retrieved_chunks"]]
    assert "g1" in chunk_ids
    assert "h1" in chunk_ids


@pytest.mark.asyncio
async def test_combined_strategy_deduplicates_by_chunk_id():
    """strategy=combined → both tools called, duplicate chunk_ids collapsed."""
    search_tool = MagicMock()
    # h1 overlaps with graph results
    search_tool.run = AsyncMock(return_value=[_make_chunk("h1"), _make_chunk("h2")])
    graph_tool = MagicMock()
    graph_tool.run = AsyncMock(return_value=[_make_chunk("g1"), _make_chunk("h1")])

    retrieve = _build_retrieve_node(search_tool, graph_tool)
    state = _make_state("combined")
    result = await retrieve(state)

    search_tool.run.assert_called_once()
    graph_tool.run.assert_called_once()
    chunk_ids = [c["chunk_id"] for c in result["retrieved_chunks"]]
    # h1 appears in both but should only be in final list once
    assert chunk_ids.count("h1") == 1
    assert "g1" in chunk_ids
    assert "h2" in chunk_ids


@pytest.mark.asyncio
async def test_fallback_chunks_do_not_duplicate_graph_chunks():
    """graph→hybrid fallback: chunk_ids already in graph results not duplicated."""
    graph_chunk = _make_chunk("shared")
    hybrid_chunk_duplicate = _make_chunk("shared")
    hybrid_chunk_new = _make_chunk("new-hybrid")

    search_tool = MagicMock()
    search_tool.run = AsyncMock(return_value=[hybrid_chunk_duplicate, hybrid_chunk_new])
    graph_tool = MagicMock()
    # Only 1 result — triggers fallback
    graph_tool.run = AsyncMock(return_value=[graph_chunk])

    retrieve = _build_retrieve_node(search_tool, graph_tool)
    state = _make_state("graph")
    result = await retrieve(state)

    chunk_ids = [c["chunk_id"] for c in result["retrieved_chunks"]]
    assert chunk_ids.count("shared") == 1
    assert "new-hybrid" in chunk_ids
