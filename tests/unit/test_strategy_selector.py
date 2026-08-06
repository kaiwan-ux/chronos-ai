"""
Unit tests for Phase 6 — select_retrieval_strategy node.
Tests the rule-based logic for strategy selection and explicit override support.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock


def _make_state(query: str, override: str = "auto", classification: str = "simple"):
    return {
        "user_query": query,
        "rewritten_query": query,
        "strategy_override": override,
        "classification": classification,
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


def _get_selector_node():
    """Build the select_retrieval_strategy node function from create_agent_graph."""
    from src.application.graphs.workflow import create_agent_graph
    _, nodes = create_agent_graph(
        search_tool=MagicMock(),
        history_tool=MagicMock(),
        citation_tool=MagicMock(),
        prompt_service=MagicMock(),
        generation_service=MagicMock(),
        graph_search_tool=MagicMock(),
    )
    return nodes["select_retrieval_strategy"]


@pytest.mark.asyncio
async def test_named_entity_query_selects_graph():
    """'Who built ...' query with entity cues → graph strategy."""
    selector = _get_selector_node()
    state = _make_state("Who developed vLLM?")
    result = await selector(state)
    assert result["retrieval_strategy"] == "graph"


@pytest.mark.asyncio
async def test_relationship_query_selects_graph():
    """Query with relationship keywords → graph strategy."""
    selector = _get_selector_node()
    state = _make_state("What is the relationship between vLLM and Chronos?")
    result = await selector(state)
    assert result["retrieval_strategy"] == "graph"


@pytest.mark.asyncio
async def test_comparison_query_selects_combined():
    """Multi-step comparison query → combined strategy."""
    selector = _get_selector_node()
    state = _make_state("Compare hybrid retrieval vs graph retrieval", classification="multi_step")
    result = await selector(state)
    assert result["retrieval_strategy"] == "combined"


@pytest.mark.asyncio
async def test_summarize_query_selects_combined():
    """Summarization query → combined strategy."""
    selector = _get_selector_node()
    state = _make_state("Summarize the retrieval pipeline", classification="multi_step")
    result = await selector(state)
    assert result["retrieval_strategy"] == "combined"


@pytest.mark.asyncio
async def test_generic_query_defaults_to_hybrid():
    """Plain question with no special keywords → hybrid strategy."""
    selector = _get_selector_node()
    state = _make_state("How does the system work?")
    result = await selector(state)
    assert result["retrieval_strategy"] == "hybrid"


@pytest.mark.asyncio
async def test_explicit_override_hybrid_is_always_respected():
    """When override='hybrid', strategy must be hybrid regardless of query content."""
    selector = _get_selector_node()
    state = _make_state("What is the relationship between X and Y?", override="hybrid")
    result = await selector(state)
    assert result["retrieval_strategy"] == "hybrid"


@pytest.mark.asyncio
async def test_explicit_override_graph_is_always_respected():
    """When override='graph', strategy must be graph regardless of query content."""
    selector = _get_selector_node()
    state = _make_state("Compare A and B", override="graph", classification="multi_step")
    result = await selector(state)
    assert result["retrieval_strategy"] == "graph"


@pytest.mark.asyncio
async def test_explicit_override_combined_is_always_respected():
    """When override='combined', strategy must be combined."""
    selector = _get_selector_node()
    state = _make_state("Generic question here", override="combined")
    result = await selector(state)
    assert result["retrieval_strategy"] == "combined"


@pytest.mark.asyncio
async def test_auto_override_does_not_bypass_rules():
    """When override='auto', rule-based logic still applies."""
    selector = _get_selector_node()
    state = _make_state("Define the concept of retrieval augmentation", override="auto")
    result = await selector(state)
    # 'what' pattern → graph
    # 'define' pattern → graph
    assert result["retrieval_strategy"] in ("graph", "hybrid")


@pytest.mark.asyncio
async def test_strategy_recorded_in_observability():
    """The selected strategy is stored in observability dict."""
    selector = _get_selector_node()
    state = _make_state("Generic query")
    result = await selector(state)
    assert "retrieval_strategy" in result["observability"]
    assert result["observability"]["retrieval_strategy"] == result["retrieval_strategy"]
