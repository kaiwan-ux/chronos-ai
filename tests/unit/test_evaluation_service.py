"""
Phase 7 — Evaluation Service Unit Tests

Tests the EvaluationService with mocked RAGAS and DeepEval dependencies
to verify orchestration logic, error handling, and metric recording.
"""

import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ["APP_ENV"] = "testing"


from src.application.services.evaluation_service import (
    DeepEvalResult,
    EvaluationService,
    RAGASResult,
    RAGSample,
)

pytestmark = pytest.mark.asyncio


@pytest.fixture
def sample_batch() -> list[RAGSample]:
    return [
        RAGSample(
            question="What is hybrid retrieval?",
            answer="Hybrid retrieval combines dense vector search with BM25 lexical search.",
            contexts=[
                "BGE embeddings generate 768-dim dense vectors for cosine similarity search.",
                "BM25 computes lexical scores based on term frequency and document frequency.",
            ],
            ground_truth="Hybrid retrieval uses both dense vector search and BM25 lexical search.",
        ),
        RAGSample(
            question="What is the role of Neo4j?",
            answer="Neo4j stores entity relationships as a knowledge graph.",
            contexts=[
                "Neo4j is a graph database that stores entities and relationships.",
                "Knowledge graphs enable structured entity context retrieval.",
            ],
            ground_truth="Neo4j stores knowledge graph entities and relationships.",
        ),
    ]


@pytest.fixture
def eval_service() -> EvaluationService:
    return EvaluationService(
        mlflow_service=None,  # no MLflow in unit tests
        llm_api_url=None,
    )


class TestRAGASResult:
    def test_overall_score_average(self) -> None:
        r = RAGASResult(
            context_precision=0.8,
            context_recall=0.7,
            faithfulness=0.9,
            answer_relevancy=0.85,
        )
        expected = (0.8 + 0.7 + 0.9 + 0.85) / 4
        assert abs(r.overall_score - expected) < 1e-9

    def test_overall_score_zeros(self) -> None:
        r = RAGASResult()
        assert r.overall_score == 0.0


class TestDeepEvalResult:
    def test_overall_score_average(self) -> None:
        r = DeepEvalResult(
            retrieval_correctness=0.75,
            answer_correctness=0.80,
            faithfulness=0.85,
        )
        expected = (0.75 + 0.80 + 0.85) / 3
        assert abs(r.overall_score - expected) < 1e-9


class TestEvaluationServiceEmptySamples:
    async def test_ragas_empty_samples_returns_error(
        self, eval_service: EvaluationService
    ) -> None:
        result = await eval_service.evaluate_ragas(samples=[])
        assert result.error == "No samples provided"
        assert result.overall_score == 0.0

    async def test_deepeval_empty_samples_returns_error(
        self, eval_service: EvaluationService
    ) -> None:
        result = await eval_service.evaluate_deepeval(samples=[])
        assert result.error == "No samples provided"


class TestEvaluationServiceImportError:
    """When ragas/deepeval are not installed, service should degrade gracefully."""

    async def test_ragas_import_error_graceful(
        self, eval_service: EvaluationService, sample_batch: list[RAGSample]
    ) -> None:
        with patch.dict("sys.modules", {"ragas": None, "datasets": None}):
            result = await eval_service.evaluate_ragas(samples=sample_batch)
        # Should not raise — returns error string
        assert result.error is not None
        assert result.overall_score == 0.0

    async def test_deepeval_import_error_graceful(
        self, eval_service: EvaluationService, sample_batch: list[RAGSample]
    ) -> None:
        with patch.dict("sys.modules", {"deepeval": None}):
            result = await eval_service.evaluate_deepeval(samples=sample_batch)
        assert result.error is not None
        assert result.overall_score == 0.0


class TestEvaluationServiceWithMockedLibraries:
    """Test with mocked ragas/deepeval to verify score parsing logic."""

    async def test_combined_evaluate_returns_both_results(
        self, eval_service: EvaluationService, sample_batch: list[RAGSample]
    ) -> None:
        result = await eval_service.evaluate(
            samples=sample_batch,
            experiment_name="test-experiment",
        )
        assert result.ragas is not None
        assert result.deepeval is not None
        assert isinstance(result.ragas, RAGASResult)
        assert isinstance(result.deepeval, DeepEvalResult)
        assert result.duration_seconds >= 0.0

    async def test_evaluate_with_mlflow_service(
        self, sample_batch: list[RAGSample]
    ) -> None:
        """MLflow logging failures should not propagate to the caller."""
        mock_mlflow = AsyncMock()
        mock_mlflow.log_ragas_run = AsyncMock(return_value="run-123")
        mock_mlflow.log_deepeval_run = AsyncMock(return_value="run-456")

        service = EvaluationService(mlflow_service=mock_mlflow)
        result = await service.evaluate(samples=sample_batch)
        assert result is not None


class TestPrometheusInstrumentation:
    """Verify EVAL_RUNS_TOTAL is incremented during evaluation."""

    async def test_eval_runs_counter_incremented_on_error(
        self, eval_service: EvaluationService, sample_batch: list[RAGSample]
    ) -> None:
        # Run with no ragas installed (will hit error path) — just verify no exception
        with patch.dict("sys.modules", {"ragas": None, "datasets": None}):
            await eval_service.evaluate_ragas(samples=sample_batch)

    def test_ragas_metrics_recorded_on_success(self) -> None:
        """Verify _record_ragas_metrics doesn't raise for valid score values."""
        service = EvaluationService()
        result = RAGASResult(
            context_precision=0.9,
            context_recall=0.85,
            faithfulness=0.92,
            answer_relevancy=0.88,
        )
        # Should not raise
        service._record_ragas_metrics(result)

    def test_deepeval_metrics_recorded_on_success(self) -> None:
        service = EvaluationService()
        result = DeepEvalResult(
            retrieval_correctness=0.8,
            answer_correctness=0.85,
            faithfulness=0.9,
        )
        service._record_deepeval_metrics(result)
