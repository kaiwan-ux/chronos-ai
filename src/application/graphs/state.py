from typing import Any, Dict, List, Optional, TypedDict
from src.domain.entities import Message


class ObservabilityMetadata(TypedDict):
    """
    Metadata recording execution stats for agent observability.
    """

    node_order: List[str]
    latencies: Dict[str, float]  # mapping of node name -> latency in seconds
    retries: int
    reflection_count: int
    total_latency: float
    retrieval_strategy: str
    graph_fallback_triggered: bool


class AgentState(TypedDict):
    """
    Workflow state containing intermediate products throughout the reasoning graph.
    """

    user_query: str
    rewritten_query: str
    conversation_id: Optional[str]
    limit: int
    history: List[Message]
    classification: str  # "simple" | "multi_step"
    sub_queries: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    reflection_count: int
    reflection_result: Dict[str, Any]  # {"sufficient": bool, "reason": str}
    prompt_messages: List[Dict[str, str]]
    generated_answer: str
    citations: List[Any]
    observability: ObservabilityMetadata
    retrieval_strategy: str  # "auto" | "hybrid" | "graph" | "combined"
    strategy_override: str   # "auto" | "hybrid" | "graph" | "combined"

