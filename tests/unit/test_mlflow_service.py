"""
Phase 7 — MLflow Service Unit Tests

Tests graceful degradation when MLflow is not installed/unavailable,
and verifies parameter/metric logging logic with mocked MLflow.
"""

import os
import pytest
from unittest.mock import MagicMock, patch

os.environ["APP_ENV"] = "testing"
os.environ["MLFLOW_ENABLED"] = "false"

from src.application.services.mlflow_service import MLflowService
from src.application.services.evaluation_service import RAGASResult, DeepEvalResult

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mlflow_service() -> MLflowService:
    return MLflowService(tracking_uri="http://localhost:5001")


class TestMLflowServiceGracefulDegradation:
    """Service must not raise when MLflow is unavailable."""

    def test_log_config_run_returns_none_when_mlflow_unavailable(
        self, mlflow_service: MLflowService
    ) -> None:
        with patch.dict("sys.modules", {"mlflow": None}):
            mlflow_service._initialized = False
            result = mlflow_service.log_config_run(
                experiment_name="test",
                run_name="test-run",
                params={"model": "test"},
            )
        assert result is None

    def test_log_retrieval_config_no_raise_when_unavailable(
        self, mlflow_service: MLflowService
    ) -> None:
        with patch.dict("sys.modules", {"mlflow": None}):
            mlflow_service._initialized = False
            result = mlflow_service.log_retrieval_config(
                strategy="hybrid",
                dense_weight=0.7,
                keyword_weight=0.3,
                chunk_size=700,
                chunk_overlap=120,
                embedding_model="BAAI/bge-base-en-v1.5",
                reranker_model="BAAI/bge-reranker-base",
            )
        assert result is None

    def test_log_llm_config_no_raise_when_unavailable(
        self, mlflow_service: MLflowService
    ) -> None:
        with patch.dict("sys.modules", {"mlflow": None}):
            mlflow_service._initialized = False
            result = mlflow_service.log_llm_config(
                model="meta-llama/Meta-Llama-3.1-8B-Instruct",
                temperature=0.0,
                max_tokens=1024,
                prompt_version="v1.0",
            )
        assert result is None

    async def test_log_ragas_run_no_raise_when_unavailable(
        self, mlflow_service: MLflowService
    ) -> None:
        ragas_result = RAGASResult(
            context_precision=0.8,
            context_recall=0.75,
            faithfulness=0.9,
            answer_relevancy=0.85,
            sample_count=5,
        )
        with patch.dict("sys.modules", {"mlflow": None}):
            mlflow_service._initialized = False
            result = await mlflow_service.log_ragas_run(
                result=ragas_result,
                experiment_name="test-ragas",
                duration=1.5,
            )
        assert result is None

    async def test_log_deepeval_run_no_raise_when_unavailable(
        self, mlflow_service: MLflowService
    ) -> None:
        deepeval_result = DeepEvalResult(
            retrieval_correctness=0.75,
            answer_correctness=0.80,
            faithfulness=0.85,
            sample_count=3,
        )
        with patch.dict("sys.modules", {"mlflow": None}):
            mlflow_service._initialized = False
            result = await mlflow_service.log_deepeval_run(
                result=deepeval_result,
                experiment_name="test-deepeval",
            )
        assert result is None


class TestMLflowServiceWithMockedMLflow:
    """Test actual logging calls with mocked MLflow SDK."""

    def test_log_config_run_calls_set_experiment(
        self, mlflow_service: MLflowService
    ) -> None:
        mock_mlflow = MagicMock()
        mock_run = MagicMock()
        mock_run.info.run_id = "test-run-id-123"
        mock_mlflow.start_run.return_value.__enter__ = MagicMock(return_value=mock_run)
        mock_mlflow.start_run.return_value.__exit__ = MagicMock(return_value=False)

        with patch.dict("sys.modules", {"mlflow": mock_mlflow}):
            mlflow_service._initialized = False
            mlflow_service.log_config_run(
                experiment_name="test-experiment",
                run_name="config-run-test",
                params={"strategy": "hybrid", "dense_weight": "0.7"},
                metrics={"recall": 0.85},
                tags={"config_type": "retrieval"},
            )

        mock_mlflow.set_experiment.assert_called_once_with("test-experiment")

    def test_log_agent_run_calls_set_experiment(
        self, mlflow_service: MLflowService
    ) -> None:
        mock_mlflow = MagicMock()
        mock_run = MagicMock()
        mock_run.info.run_id = "agent-run-id-456"
        mock_mlflow.start_run.return_value.__enter__ = MagicMock(return_value=mock_run)
        mock_mlflow.start_run.return_value.__exit__ = MagicMock(return_value=False)

        observability = {
            "total_latency": 3.5,
            "retries": 1,
            "reflection_count": 2,
            "retrieval_strategy": "hybrid",
            "graph_fallback_triggered": False,
            "node_order": ["load_history", "retrieve", "reflect", "generate_answer"],
            "latencies": {
                "load_history": 0.01,
                "retrieve": 1.2,
                "reflect": 0.3,
                "generate_answer": 1.5,
            },
        }

        with patch.dict("sys.modules", {"mlflow": mock_mlflow}):
            mlflow_service._initialized = False
            mlflow_service.log_agent_run(
                observability=observability,
                query="test query",
            )

        mock_mlflow.set_experiment.assert_called_once_with("chronos-agent-runs")


class TestMLflowServiceInitialization:
    """Test the lazy initialization logic."""

    def test_ensure_initialized_false_when_mlflow_not_installed(self) -> None:
        service = MLflowService(tracking_uri="http://localhost:5001")
        with patch.dict("sys.modules", {"mlflow": None}):
            result = service._ensure_initialized()
        assert result is False

    def test_ensure_initialized_handles_connection_error(self) -> None:
        mock_mlflow = MagicMock()
        mock_mlflow.set_tracking_uri.side_effect = ConnectionError("Cannot connect")

        service = MLflowService(tracking_uri="http://unreachable:9999")
        with patch.dict("sys.modules", {"mlflow": mock_mlflow}):
            result = service._ensure_initialized()
        # Should return False gracefully
        assert result is False
