"""
Phase 7 — Prometheus Metrics Unit Tests

Verifies that all Prometheus metric objects are correctly defined
and that instrumentation calls work without errors in the test environment.
"""

import os
import pytest

os.environ["APP_ENV"] = "testing"


class TestMetricsDefinition:
    """Ensure all Phase 7 metric objects are importable and correctly typed."""

    def test_http_metrics_importable(self) -> None:
        from src.core.metrics import (
            HTTP_REQUEST_DURATION_SECONDS,
            HTTP_REQUESTS_IN_FLIGHT,
            HTTP_REQUESTS_TOTAL,
        )
        from prometheus_client import Counter, Gauge, Histogram

        assert isinstance(HTTP_REQUESTS_TOTAL, Counter)
        assert isinstance(HTTP_REQUEST_DURATION_SECONDS, Histogram)
        assert isinstance(HTTP_REQUESTS_IN_FLIGHT, Gauge)

    def test_llm_metrics_importable(self) -> None:
        from src.core.metrics import (
            LLM_REQUEST_LATENCY_SECONDS,
            LLM_REQUESTS_TOTAL,
            LLM_STREAM_CHUNKS_TOTAL,
            LLM_TOKENS_GENERATED_TOTAL,
        )
        from prometheus_client import Counter, Histogram

        assert isinstance(LLM_REQUEST_LATENCY_SECONDS, Histogram)
        assert isinstance(LLM_REQUESTS_TOTAL, Counter)
        assert isinstance(LLM_TOKENS_GENERATED_TOTAL, Counter)
        assert isinstance(LLM_STREAM_CHUNKS_TOTAL, Counter)

    def test_retrieval_metrics_importable(self) -> None:
        from src.core.metrics import (
            BM25_LATENCY_SECONDS,
            EMBEDDING_LATENCY_SECONDS,
            RERANKER_LATENCY_SECONDS,
            RETRIEVAL_LATENCY_SECONDS,
            RETRIEVAL_RESULTS_COUNT,
        )
        from prometheus_client import Histogram

        assert isinstance(RETRIEVAL_LATENCY_SECONDS, Histogram)
        assert isinstance(RETRIEVAL_RESULTS_COUNT, Histogram)
        assert isinstance(EMBEDDING_LATENCY_SECONDS, Histogram)
        assert isinstance(RERANKER_LATENCY_SECONDS, Histogram)
        assert isinstance(BM25_LATENCY_SECONDS, Histogram)

    def test_agent_metrics_importable(self) -> None:
        from src.core.metrics import (
            AGENT_GRAPH_FALLBACK_TOTAL,
            AGENT_NODE_LATENCY_SECONDS,
            AGENT_REFLECTION_RETRIES_TOTAL,
            AGENT_REQUESTS_TOTAL,
            AGENT_WORKFLOW_LATENCY_SECONDS,
        )
        from prometheus_client import Counter, Histogram

        assert isinstance(AGENT_WORKFLOW_LATENCY_SECONDS, Histogram)
        assert isinstance(AGENT_NODE_LATENCY_SECONDS, Histogram)
        assert isinstance(AGENT_REFLECTION_RETRIES_TOTAL, Counter)
        assert isinstance(AGENT_GRAPH_FALLBACK_TOTAL, Counter)
        assert isinstance(AGENT_REQUESTS_TOTAL, Counter)

    def test_qdrant_metrics_importable(self) -> None:
        from src.core.metrics import (
            QDRANT_OPERATIONS_TOTAL,
            QDRANT_SEARCH_LATENCY_SECONDS,
            QDRANT_UPSERT_LATENCY_SECONDS,
        )
        from prometheus_client import Counter, Histogram

        assert isinstance(QDRANT_SEARCH_LATENCY_SECONDS, Histogram)
        assert isinstance(QDRANT_UPSERT_LATENCY_SECONDS, Histogram)
        assert isinstance(QDRANT_OPERATIONS_TOTAL, Counter)

    def test_neo4j_metrics_importable(self) -> None:
        from src.core.metrics import (
            NEO4J_OPERATIONS_TOTAL,
            NEO4J_QUERY_LATENCY_SECONDS,
        )
        from prometheus_client import Counter, Histogram

        assert isinstance(NEO4J_QUERY_LATENCY_SECONDS, Histogram)
        assert isinstance(NEO4J_OPERATIONS_TOTAL, Counter)

    def test_eval_metrics_importable(self) -> None:
        from src.core.metrics import (
            EVAL_DEEPEVAL_SCORE,
            EVAL_RAGAS_SCORE,
            EVAL_RUNS_TOTAL,
        )
        from prometheus_client import Counter, Histogram

        assert isinstance(EVAL_RAGAS_SCORE, Histogram)
        assert isinstance(EVAL_DEEPEVAL_SCORE, Histogram)
        assert isinstance(EVAL_RUNS_TOTAL, Counter)

    def test_app_info_importable(self) -> None:
        from src.core.metrics import APP_INFO
        from prometheus_client import Info

        assert isinstance(APP_INFO, Info)


class TestMetricsInstrumentation:
    """Verify that metric recording calls work without errors."""

    def test_http_counter_increment(self) -> None:
        from src.core.metrics import HTTP_REQUESTS_TOTAL

        # Should not raise
        HTTP_REQUESTS_TOTAL.labels(
            method="GET", endpoint="/health", status_code="200"
        ).inc()

    def test_http_histogram_observe(self) -> None:
        from src.core.metrics import HTTP_REQUEST_DURATION_SECONDS

        HTTP_REQUEST_DURATION_SECONDS.labels(
            method="POST", endpoint="/chat"
        ).observe(0.25)

    def test_llm_latency_observe(self) -> None:
        from src.core.metrics import LLM_REQUEST_LATENCY_SECONDS

        LLM_REQUEST_LATENCY_SECONDS.labels(
            model="test-model", request_type="sync"
        ).observe(1.5)

    def test_retrieval_latency_observe(self) -> None:
        from src.core.metrics import RETRIEVAL_LATENCY_SECONDS

        RETRIEVAL_LATENCY_SECONDS.labels(strategy="hybrid").observe(0.3)

    def test_agent_workflow_observe(self) -> None:
        from src.core.metrics import AGENT_WORKFLOW_LATENCY_SECONDS

        AGENT_WORKFLOW_LATENCY_SECONDS.observe(2.1)

    def test_agent_node_latency_observe(self) -> None:
        from src.core.metrics import AGENT_NODE_LATENCY_SECONDS

        AGENT_NODE_LATENCY_SECONDS.labels(node_name="retrieve").observe(0.15)
        AGENT_NODE_LATENCY_SECONDS.labels(node_name="reflect").observe(0.05)

    def test_eval_ragas_observe(self) -> None:
        from src.core.metrics import EVAL_RAGAS_SCORE

        EVAL_RAGAS_SCORE.labels(metric="faithfulness").observe(0.87)
        EVAL_RAGAS_SCORE.labels(metric="context_precision").observe(0.72)

    def test_eval_deepeval_observe(self) -> None:
        from src.core.metrics import EVAL_DEEPEVAL_SCORE

        EVAL_DEEPEVAL_SCORE.labels(metric="answer_correctness").observe(0.81)

    def test_qdrant_ops_counter(self) -> None:
        from src.core.metrics import QDRANT_OPERATIONS_TOTAL

        QDRANT_OPERATIONS_TOTAL.labels(operation="search", status="success").inc()
        QDRANT_OPERATIONS_TOTAL.labels(operation="upsert", status="success").inc()
        QDRANT_OPERATIONS_TOTAL.labels(operation="search", status="error").inc()

    def test_neo4j_ops_counter(self) -> None:
        from src.core.metrics import NEO4J_OPERATIONS_TOTAL

        NEO4J_OPERATIONS_TOTAL.labels(operation="search", status="success").inc()
        NEO4J_OPERATIONS_TOTAL.labels(operation="upsert_entities", status="success").inc()
