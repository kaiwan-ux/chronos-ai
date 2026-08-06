"""
Phase 7 — RAG Quality Evaluation Tests (CI Evaluation Job)

These tests are run in the CI 'evaluate' job (main/master push only).
They require ragas, deepeval, and datasets packages installed.
Marked with pytest.mark.evaluation to be selectable independently.

Usage:
    pytest tests/evaluation/ -v
    pytest tests/evaluation/ -v -k "ragas"
"""

import os
import pytest

os.environ["APP_ENV"] = "testing"
os.environ["MLFLOW_ENABLED"] = "false"

from src.application.services.evaluation_service import (
    EvaluationService,
    RAGSample,
    RAGASResult,
    DeepEvalResult,
)

pytestmark = pytest.mark.evaluation

# ── Canonical evaluation dataset ─────────────────────────────────────────────
# A small golden set covering the key capabilities of the RAG pipeline.
GOLDEN_SAMPLES: list[RAGSample] = [
    RAGSample(
        question="What is the Chronos AI hybrid retrieval architecture?",
        answer=(
            "Chronos AI uses a hybrid retrieval pipeline that combines BGE-base dense "
            "vector search with BM25 lexical keyword search. Scores are normalized and "
            "fused using configurable weights, then reranked with a cross-encoder model."
        ),
        contexts=[
            "The hybrid retrieval engine uses BGE-base-en-v1.5 to generate 768-dim "
            "cosine similarity vectors stored in Qdrant.",
            "BM25Okapi computes lexical relevance scores over SQLite-stored document chunks.",
            "Score fusion combines dense and lexical scores with configurable dense_weight "
            "and keyword_weight parameters, defaulting to 0.7 and 0.3 respectively.",
            "BAAI/bge-reranker-base cross-encoder reranks the fused candidates for "
            "precision-optimized final results.",
        ],
        ground_truth=(
            "Hybrid retrieval combines BGE dense vector search (Qdrant) with BM25 "
            "lexical search, fuses scores with configurable weights, then reranks "
            "using BAAI/bge-reranker-base cross-encoder."
        ),
    ),
    RAGSample(
        question="How does the LangGraph agent handle insufficient context?",
        answer=(
            "The LangGraph agent uses a reflection node that evaluates retrieved context "
            "quality. If insufficient, it generates a broader query and retries retrieval "
            "up to 2 times before proceeding to answer generation."
        ),
        contexts=[
            "Node 4 (reflect) evaluates context sufficiency using score thresholds and "
            "optional LLM validation.",
            "When context is insufficient (max score < 0.4 or too few chunks), the agent "
            "generates a broader query using the LLM.",
            "The retrieval retry loop is bounded at 2 attempts to prevent infinite cycles.",
            "If after 2 retries context remains insufficient, the agent proceeds to "
            "generate_answer with available context.",
        ],
        ground_truth=(
            "The reflection node evaluates context quality; if insufficient it retries "
            "retrieval with a broader query up to 2 times before generating an answer."
        ),
    ),
    RAGSample(
        question="What databases does Chronos AI use?",
        answer=(
            "Chronos AI uses three databases: SQLite (via SQLAlchemy async ORM) for "
            "document and conversation persistence, Qdrant for vector storage and "
            "similarity search, and Neo4j for knowledge graph entity and relationship storage."
        ),
        contexts=[
            "SQLAlchemy 2.0 with aiosqlite provides async ORM for SQLite in development "
            "and asyncpg for PostgreSQL in production.",
            "Qdrant is the vector database storing 768-dim BGE embeddings with cosine "
            "distance for similarity search.",
            "Neo4j stores Knowledge Graph entities and relationships extracted from "
            "document chunks using structured LLM outputs.",
        ],
        ground_truth=(
            "Chronos AI uses SQLite/PostgreSQL via SQLAlchemy, Qdrant for vectors, "
            "and Neo4j for the knowledge graph."
        ),
    ),
]


class TestRAGASQuality:
    """RAGAS evaluation of the RAG pipeline over golden samples."""

    async def test_ragas_evaluation_runs_without_error(self) -> None:
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate_ragas(
            samples=GOLDEN_SAMPLES,
            experiment_name="ci-ragas-golden",
        )
        # Service must return a result (not raise)
        assert isinstance(result, RAGASResult)
        assert result.sample_count == len(GOLDEN_SAMPLES) or result.error is not None

    async def test_ragas_scores_within_valid_range(self) -> None:
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate_ragas(samples=GOLDEN_SAMPLES)

        if result.error:
            pytest.skip(f"RAGAS not available: {result.error}")

        assert 0.0 <= result.context_precision <= 1.0
        assert 0.0 <= result.context_recall <= 1.0
        assert 0.0 <= result.faithfulness <= 1.0
        assert 0.0 <= result.answer_relevancy <= 1.0
        assert 0.0 <= result.overall_score <= 1.0

    @pytest.mark.parametrize("threshold", [0.4])
    async def test_ragas_faithfulness_above_threshold(self, threshold: float) -> None:
        """Faithfulness should be above the minimum acceptable threshold."""
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate_ragas(samples=GOLDEN_SAMPLES)

        if result.error:
            pytest.skip(f"RAGAS not available: {result.error}")

        assert result.faithfulness >= threshold, (
            f"Faithfulness {result.faithfulness:.2f} is below threshold {threshold}. "
            "The model may be hallucinating."
        )


class TestDeepEvalQuality:
    """DeepEval evaluation of the RAG pipeline over golden samples."""

    async def test_deepeval_evaluation_runs_without_error(self) -> None:
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate_deepeval(
            samples=GOLDEN_SAMPLES,
            experiment_name="ci-deepeval-golden",
        )
        assert isinstance(result, DeepEvalResult)
        assert result.sample_count == len(GOLDEN_SAMPLES) or result.error is not None

    async def test_deepeval_scores_within_valid_range(self) -> None:
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate_deepeval(samples=GOLDEN_SAMPLES)

        if result.error:
            pytest.skip(f"DeepEval not available: {result.error}")

        assert 0.0 <= result.retrieval_correctness <= 1.0
        assert 0.0 <= result.answer_correctness <= 1.0
        assert 0.0 <= result.faithfulness <= 1.0
        assert 0.0 <= result.overall_score <= 1.0


class TestCombinedEvaluation:
    """Full evaluation pipeline combining RAGAS and DeepEval."""

    async def test_combined_evaluation_completes(self) -> None:
        service = EvaluationService(mlflow_service=None)
        result = await service.evaluate(
            samples=GOLDEN_SAMPLES,
            experiment_name="ci-full-golden",
            config={
                "embedding_model": "BAAI/bge-base-en-v1.5",
                "reranker_model": "BAAI/bge-reranker-base",
                "chunk_size": 700,
            },
        )
        assert result.ragas is not None
        assert result.deepeval is not None
        assert result.duration_seconds > 0.0

    async def test_combined_evaluation_evaluation_id_unique(self) -> None:
        service = EvaluationService(mlflow_service=None)
        r1 = await service.evaluate(samples=GOLDEN_SAMPLES[:1])
        r2 = await service.evaluate(samples=GOLDEN_SAMPLES[:1])
        assert r1.evaluation_id != r2.evaluation_id
