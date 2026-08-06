import logging
import time
from typing import Any, Callable, Dict, Tuple, List
from langgraph.graph import END, StateGraph

from src.core.config import settings
from src.application.graphs.state import AgentState

logger = logging.getLogger("chronos.application.graphs.workflow")

# Multi-step keywords for rule-based classification
MULTI_STEP_KEYWORDS = {
    "compare", "comparison", "contrast", "versus", "vs", "summarize",
    "summarization", "summary", "differences", "difference", "similarities",
    "list", "analyze", "analysis",
}


def create_agent_graph(
    search_tool,
    history_tool,
    citation_tool,
    prompt_service,
    generation_service,
    graph_search_tool=None,
) -> Tuple[Any, Dict[str, Callable]]:
    """
    Graph Factory — constructs the LangGraph StateGraph and returns:
      1. compiled_graph: the runnable LangGraph CompiledStateGraph
      2. nodes: dict of node name -> async node function for direct invocation
    All business logic tools and services are injected.
    """

    # ─────────────────────────────────────────────────────────────────────────
    # Node 1: Load History Context
    # ─────────────────────────────────────────────────────────────────────────
    async def load_history(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        history = []
        convo_id = state.get("conversation_id")
        if convo_id:
            history = await history_tool.run(convo_id)

        obs = dict(state.get("observability") or {
            "node_order": [], "latencies": {}, "retries": 0,
            "reflection_count": 0, "total_latency": 0.0,
            "retrieval_strategy": "hybrid", "graph_fallback_triggered": False
        })
        obs["node_order"] = list(obs.get("node_order", [])) + ["load_history"]
        obs["latencies"] = {**obs.get("latencies", {}), "load_history": time.perf_counter() - start}
        return {"history": history, "observability": obs}

    # ─────────────────────────────────────────────────────────────────────────
    # Node 2: Classify and Rewrite Query
    # ─────────────────────────────────────────────────────────────────────────
    async def classify_and_rewrite(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        query = state["user_query"]
        history_msgs = state.get("history") or []

        # Deterministic classification avoids an extra provider round trip on
        # every ordinary question.
        query_tokens = set(query.lower().replace(",", " ").replace("?", " ").split())
        if query_tokens & MULTI_STEP_KEYWORDS:
            classification = "multi_step"
        elif state.get("_latency_optimized"):
            classification = "simple"
        else:
            classify_prompt = (
                "Classify the query with exactly one word: 'multi_step' for a "
                "comparison or multi-topic summary, otherwise 'simple'.\n\n"
                f"Query: {query}"
            )
            try:
                response = await generation_service.generate(
                    messages=[{"role": "user", "content": classify_prompt}],
                    temperature=0.0,
                    max_tokens=5,
                )
                raw = response["choices"][0]["message"]["content"].lower()
                classification = (
                    "multi_step" if "multi_step" in raw else "simple"
                )
            except Exception:
                classification = "simple"

        rewritten_query = query
        sub_queries: list[str] = []

        history_context = "\n".join(
            [f"{m.role}: {m.content}" for m in (history_msgs[-3:] if history_msgs else [])]
        )

        pronouns = {
            "it", "its", "that", "this", "they", "them", "their",
            "those", "these", "he", "she",
        }
        # Rewriting only helps when prior context is needed to resolve a
        # reference. Self-contained questions go straight to retrieval.
        if (
            classification == "simple"
            and (
                not state.get("_latency_optimized")
                or (history_msgs and query_tokens & pronouns)
            )
        ):
            rewrite_prompt = (
                "Rewrite the user query to be self-contained and descriptive for vector search. "
                "Resolve pronouns using the conversation history. "
                f"\nHistory:\n{history_context}\nQuery: {query}\n"
                "Output ONLY the rewritten query."
            )
            try:
                res = await generation_service.generate(
                    messages=[{"role": "user", "content": rewrite_prompt}],
                    temperature=0.0,
                    max_tokens=60,
                )
                rewritten_query = res["choices"][0]["message"]["content"].strip().strip('"')
            except Exception as e:
                logger.warning(f"Query rewriting failed: {e}")
        elif classification == "multi_step":
            sub_prompt = (
                "Generate exactly two distinct sub-queries for the following comparison/summarization request. "
                f"\nHistory:\n{history_context}\nQuery: {query}\n"
                "Output two sub-queries separated by a newline. No numbering or preamble."
            )
            try:
                res = await generation_service.generate(
                    messages=[{"role": "user", "content": sub_prompt}],
                    temperature=0.0,
                    max_tokens=100,
                )
                lines = res["choices"][0]["message"]["content"].strip().split("\n")
                sub_queries = [l.strip().strip('"') for l in lines if l.strip()][:2]
                if not sub_queries:
                    sub_queries = [query, query]
            except Exception as e:
                logger.warning(f"Sub-query generation failed: {e}")
                sub_queries = [query, query]

        obs = dict(state.get("observability", {}))
        obs["node_order"] = list(obs.get("node_order", [])) + ["classify_and_rewrite"]
        obs["latencies"] = {**obs.get("latencies", {}), "classify_and_rewrite": time.perf_counter() - start}

        return {
            "classification": classification,
            "rewritten_query": rewritten_query,
            "sub_queries": sub_queries,
            "observability": obs,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Node 2.5: Select Retrieval Strategy
    # ─────────────────────────────────────────────────────────────────────────
    async def select_retrieval_strategy(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        query = state["user_query"].lower()
        override = state.get("strategy_override") or "auto"
        classification = state.get("classification") or "simple"

        if override != "auto":
            strategy = override
        else:
            # Detect Graph vs Hybrid vs Combined
            words = set(query.replace("?", " ").replace(",", " ").replace(".", " ").split())
            relationship_keywords = {"relationship", "relate", "relation", "connect", "connection", "between", "link", "association"}
            entity_keywords = {"who", "what", "which", "define", "concept", "details", "definition"}

            if words & relationship_keywords:
                strategy = "graph"
            elif words & entity_keywords or query.startswith("tell me about"):
                strategy = "graph"
            elif classification == "multi_step":
                strategy = "combined"
            else:
                strategy = "hybrid"

        obs = dict(state.get("observability", {}))
        obs["node_order"] = list(obs.get("node_order", [])) + ["select_retrieval_strategy"]
        obs["latencies"] = {**obs.get("latencies", {}), "select_retrieval_strategy": time.perf_counter() - start}
        obs["retrieval_strategy"] = strategy
        obs["graph_fallback_triggered"] = obs.get("graph_fallback_triggered", False)

        return {
            "retrieval_strategy": strategy,
            "observability": obs,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Node 3: Retrieve Context Chunks
    # ─────────────────────────────────────────────────────────────────────────
    async def retrieve(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        classification = state.get("classification", "simple")
        strategy = state.get("retrieval_strategy") or "hybrid"
        limit = state.get("limit", 5)
        fallback_triggered = False

        async def run_retrieval_for_query(query_text: str) -> List[Dict[str, Any]]:
            nonlocal fallback_triggered
            results = []
            if strategy == "graph" and graph_search_tool is not None:
                results = await graph_search_tool.run(query=query_text, limit=limit)
                if len(results) < settings.GRAPH_FALLBACK_THRESHOLD:
                    fallback_triggered = True
                    hybrid_hits = await search_tool.run(query=query_text, limit=limit)
                    seen = {c["chunk_id"] for c in results if "chunk_id" in c}
                    for h in hybrid_hits:
                        if h.get("chunk_id") not in seen:
                            results.append(h)
            elif strategy == "combined" and graph_search_tool is not None:
                graph_hits = await graph_search_tool.run(query=query_text, limit=limit)
                hybrid_hits = await search_tool.run(query=query_text, limit=limit)
                seen = set()
                for h in graph_hits + hybrid_hits:
                    cid = h.get("chunk_id")
                    if cid and cid not in seen:
                        seen.add(cid)
                        results.append(h)
                results.sort(key=lambda x: x.get("rerank_score") or x.get("score") or 0.0, reverse=True)
            else:
                results = await search_tool.run(query=query_text, limit=limit)
            return results

        merged: list[dict] = []
        if classification == "simple":
            q = state.get("rewritten_query") or state["user_query"]
            merged = await run_retrieval_for_query(q)
        else:
            sub_queries = state.get("sub_queries") or [state["user_query"]]
            seen: set[str] = set()
            for sub_q in sub_queries:
                chunks = await run_retrieval_for_query(sub_q)
                for c in chunks:
                    cid = c.get("chunk_id")
                    if cid not in seen:
                        seen.add(cid)
                        merged.append(c)
            merged.sort(key=lambda x: x.get("rerank_score") or x.get("score") or 0.0, reverse=True)

        obs = dict(state.get("observability", {}))
        obs["node_order"] = list(obs.get("node_order", [])) + ["retrieve"]
        obs["latencies"] = {**obs.get("latencies", {}), "retrieve": time.perf_counter() - start}
        if fallback_triggered:
            obs["graph_fallback_triggered"] = True

        return {"retrieved_chunks": merged, "observability": obs}

    # ─────────────────────────────────────────────────────────────────────────
    # Node 4: Reflect on Context Quality
    # ─────────────────────────────────────────────────────────────────────────
    async def reflect(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        chunks = state.get("retrieved_chunks") or []
        limit = state.get("limit", 5)
        query = state["user_query"]
        reflection_count = state.get("reflection_count", 0)

        # Step 1: fast threshold checks (no LLM)
        sufficient = True
        reason = "Score threshold check passed."

        if not chunks:
            sufficient = False
            reason = "No document chunks retrieved."
        else:
            max_score = max(c.get("rerank_score") or c.get("score") or 0.0 for c in chunks)
            if len(chunks) < max(1, limit // 2) or max_score < 0.4:
                sufficient = False
                reason = (
                    f"Low coverage: {len(chunks)} chunks retrieved, "
                    f"max score={max_score:.2f} (threshold 0.4)."
                )

        if not sufficient and not state.get("_latency_optimized"):
            context_snippets = "\n".join(
                f"[{index + 1}] {chunk.get('text', '')}"
                for index, chunk in enumerate(chunks[:3])
            )
            reflection_prompt = (
                "Evaluate whether this context can answer the query. Reply with "
                "'SUFFICIENT' or 'INSUFFICIENT: <reason>'.\n"
                f"Query: {query}\nContext:\n{context_snippets}"
            )
            try:
                response = await generation_service.generate(
                    messages=[{"role": "user", "content": reflection_prompt}],
                    temperature=0.0,
                    max_tokens=50,
                )
                content = response["choices"][0]["message"]["content"].strip()
                sufficient = content.upper().startswith("SUFFICIENT")
                reason = (
                    "LLM reflection verified sufficient context."
                    if sufficient
                    else content
                )
            except Exception as error:
                logger.warning("LLM reflection failed: %s", error)

        obs = dict(state.get("observability", {}))
        obs["node_order"] = list(obs.get("node_order", [])) + ["reflect"]
        obs["latencies"] = {**obs.get("latencies", {}), "reflect": time.perf_counter() - start}
        obs["reflection_count"] = obs.get("reflection_count", 0) + 1

        retry_query = state.get("rewritten_query") or query
        if (
            not sufficient
            and reflection_count < 1
            and not state.get("_latency_optimized")
        ):
            obs["retries"] = obs.get("retries", 0) + 1
            expand_prompt = (
                f"Broaden this search query with synonyms. Output only the query: {query}"
            )
            try:
                response = await generation_service.generate(
                    messages=[{"role": "user", "content": expand_prompt}],
                    temperature=0.0,
                    max_tokens=60,
                )
                retry_query = response["choices"][0]["message"]["content"].strip()
            except Exception:
                pass

        return {
            "reflection_result": {"sufficient": sufficient, "reason": reason},
            "reflection_count": reflection_count + 1,
            "rewritten_query": retry_query,
            "observability": obs,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Node 5: Generate Answer
    # ─────────────────────────────────────────────────────────────────────────
    async def generate_answer(state: AgentState) -> Dict[str, Any]:
        start = time.perf_counter()
        query = state["user_query"]
        chunks = state.get("retrieved_chunks") or []
        history = state.get("history") or []

        citations = citation_tool.run(chunks)
        prompt_messages = prompt_service.build_chat_messages(
            query=query, context_chunks=chunks, history=history,
        )

        response_data = await generation_service.generate(messages=prompt_messages)
        generated_answer = response_data["choices"][0]["message"]["content"]

        obs = dict(state.get("observability", {}))
        obs["node_order"] = list(obs.get("node_order", [])) + ["generate_answer"]
        obs["latencies"] = {**obs.get("latencies", {}), "generate_answer": time.perf_counter() - start}

        return {
            "prompt_messages": prompt_messages,
            "generated_answer": generated_answer,
            "citations": citations,
            "observability": obs,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Conditional Router
    # ─────────────────────────────────────────────────────────────────────────
    def route_after_reflection(state: AgentState) -> str:
        result = state.get("reflection_result") or {"sufficient": True}
        count = state.get("reflection_count", 0)
        if not result.get("sufficient") and count < 2:
            return "retrieve"
        return "generate_answer"

    # ─────────────────────────────────────────────────────────────────────────
    # Compile LangGraph
    # ─────────────────────────────────────────────────────────────────────────
    workflow = StateGraph(AgentState)
    workflow.add_node("load_history", load_history)
    workflow.add_node("classify_and_rewrite", classify_and_rewrite)
    workflow.add_node("select_retrieval_strategy", select_retrieval_strategy)
    workflow.add_node("retrieve", retrieve)
    workflow.add_node("reflect", reflect)
    workflow.add_node("generate_answer", generate_answer)

    workflow.set_entry_point("load_history")
    workflow.add_edge("load_history", "classify_and_rewrite")
    workflow.add_edge("classify_and_rewrite", "select_retrieval_strategy")
    workflow.add_edge("select_retrieval_strategy", "retrieve")
    workflow.add_edge("retrieve", "reflect")
    workflow.add_conditional_edges("reflect", route_after_reflection, {
        "retrieve": "retrieve",
        "generate_answer": "generate_answer",
    })
    workflow.add_edge("generate_answer", END)

    compiled = workflow.compile()

    # Expose node functions directly for programmatic invocation (AssistantService & tests)
    nodes = {
        "load_history": load_history,
        "classify_and_rewrite": classify_and_rewrite,
        "select_retrieval_strategy": select_retrieval_strategy,
        "retrieve": retrieve,
        "reflect": reflect,
        "generate_answer": generate_answer,
        "route_after_reflection": route_after_reflection,
    }

    return compiled, nodes
