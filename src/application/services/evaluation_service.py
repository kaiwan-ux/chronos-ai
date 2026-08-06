"""
Evaluation Service — Application Layer (Phase 7)

Orchestrates RAGAS and DeepEval evaluation pipelines for the RAG system.
Evaluates:
  - RAGAS: context_precision, context_recall, faithfulness, answer_relevancy
  - DeepEval: retrieval correctness, answer correctness, faithfulness

Results are:
  1. Recorded to Prometheus metrics
  2. Logged to MLflow as experiment runs
  3. Returned as structured EvaluationResult objects

This service is decoupled from HTTP concerns and is safe to call
from background tasks, test suites, or scheduled jobs.
"""

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from src.core.metrics import EVAL_DEEPEVAL_SCORE, EVAL_RAGAS_SCORE, EVAL_RUNS_TOTAL

logger = logging.getLogger("chronos.application.evaluation")


@dataclass
class RAGSample:
    """A single ground-truth sample for evaluation."""

    question: str
    answer: str
    contexts: list[str]
    ground_truth: str = ""
    conversation_id: Optional[str] = None


@dataclass
class RAGASResult:
    """Structured result from a RAGAS evaluation run."""

    context_precision: float = 0.0
    context_recall: float = 0.0
    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    sample_count: int = 0
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    error: Optional[str] = None

    @property
    def overall_score(self) -> float:
        """Arithmetic mean of all four RAGAS metrics."""
        return (
            self.context_precision
            + self.context_recall
            + self.faithfulness
            + self.answer_relevancy
        ) / 4.0


@dataclass
class DeepEvalResult:
    """Structured result from a DeepEval evaluation run."""

    retrieval_correctness: float = 0.0
    answer_correctness: float = 0.0
    faithfulness: float = 0.0
    sample_count: int = 0
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    error: Optional[str] = None

    @property
    def overall_score(self) -> float:
        return (
            self.retrieval_correctness + self.answer_correctness + self.faithfulness
        ) / 3.0


@dataclass
class EvaluationResult:
    """Combined evaluation result from both RAGAS and DeepEval."""

    ragas: RAGASResult
    deepeval: DeepEvalResult
    evaluation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    config: dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0


class EvaluationService:
    """
    Orchestrates the full RAG evaluation pipeline.

    Integrates RAGAS for retrieval quality metrics and DeepEval
    for LangGraph workflow and answer quality metrics.
    Instruments results to Prometheus and MLflow.
    """

    def __init__(
        self,
        mlflow_service: Optional[Any] = None,
        llm_api_url: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        llm_model: Optional[str] = None,
    ) -> None:
        self._mlflow = mlflow_service
        self._llm_api_url = llm_api_url
        self._llm_api_key = llm_api_key
        self._llm_model = llm_model

    # ── RAGAS Evaluation ──────────────────────────────────────────────────────

    async def evaluate_ragas(
        self,
        samples: list[RAGSample],
        experiment_name: str = "chronos-ragas-eval",
        run_tags: Optional[dict[str, str]] = None,
    ) -> RAGASResult:
        """
        Run RAGAS evaluation over a batch of RAG samples.
        Metrics: context_precision, context_recall, faithfulness, answer_relevancy.

        Falls back gracefully if ragas is not installed.
        """
        if not samples:
            logger.warning("RAGAS evaluation called with empty sample set.")
            return RAGASResult(error="No samples provided")

        start = time.perf_counter()
        result = RAGASResult(sample_count=len(samples))

        try:
            from datasets import Dataset
            from ragas import evaluate
            from ragas.metrics import (
                answer_relevancy,
                context_precision,
                context_recall,
                faithfulness,
            )

            # Build HuggingFace Dataset in the format RAGAS expects
            data = {
                "question": [s.question for s in samples],
                "answer": [s.answer for s in samples],
                "contexts": [s.contexts for s in samples],
                "ground_truth": [s.ground_truth for s in samples],
            }
            dataset = Dataset.from_dict(data)

            metrics = [context_precision, context_recall, faithfulness, answer_relevancy]

            # Configure LLM wrapper for RAGAS if available
            ragas_llm = self._build_ragas_llm()
            eval_kwargs: dict[str, Any] = {"dataset": dataset, "metrics": metrics}
            if ragas_llm:
                eval_kwargs["llm"] = ragas_llm

            scores = evaluate(**eval_kwargs)

            result.context_precision = float(scores.get("context_precision", 0.0) or 0.0)
            result.context_recall = float(scores.get("context_recall", 0.0) or 0.0)
            result.faithfulness = float(scores.get("faithfulness", 0.0) or 0.0)
            result.answer_relevancy = float(scores.get("answer_relevancy", 0.0) or 0.0)

            logger.info(
                "RAGAS evaluation complete",
                extra={
                    "context_precision": result.context_precision,
                    "context_recall": result.context_recall,
                    "faithfulness": result.faithfulness,
                    "answer_relevancy": result.answer_relevancy,
                    "sample_count": len(samples),
                },
            )

            # Instrument Prometheus
            self._record_ragas_metrics(result)
            EVAL_RUNS_TOTAL.labels(eval_type="ragas", status="success").inc()

            # Log to MLflow
            if self._mlflow:
                await self._mlflow.log_ragas_run(
                    result=result,
                    experiment_name=experiment_name,
                    tags=run_tags or {},
                    duration=time.perf_counter() - start,
                )

        except ImportError:
            msg = "ragas package not installed. Install with: pip install ragas datasets"
            logger.warning(msg)
            result.error = msg
            EVAL_RUNS_TOTAL.labels(eval_type="ragas", status="error").inc()
        except Exception as e:
            msg = f"RAGAS evaluation failed: {e}"
            logger.error(msg, exc_info=True)
            result.error = msg
            EVAL_RUNS_TOTAL.labels(eval_type="ragas", status="error").inc()

        return result

    # ── DeepEval Evaluation ───────────────────────────────────────────────────

    async def evaluate_deepeval(
        self,
        samples: list[RAGSample],
        experiment_name: str = "chronos-deepeval-eval",
        run_tags: Optional[dict[str, str]] = None,
    ) -> DeepEvalResult:
        """
        Run DeepEval evaluation over a batch of RAG samples.
        Metrics: retrieval correctness, answer correctness, faithfulness.

        Falls back gracefully if deepeval is not installed.
        """
        if not samples:
            logger.warning("DeepEval evaluation called with empty sample set.")
            return DeepEvalResult(error="No samples provided")

        start = time.perf_counter()
        result = DeepEvalResult(sample_count=len(samples))

        try:
            from deepeval import evaluate as deepeval_evaluate
            from deepeval.metrics import (
                AnswerRelevancyMetric,
                ContextualPrecisionMetric,
                FaithfulnessMetric,
            )
            from deepeval.test_case import LLMTestCase

            test_cases = [
                LLMTestCase(
                    input=s.question,
                    actual_output=s.answer,
                    expected_output=s.ground_truth,
                    retrieval_context=s.contexts,
                )
                for s in samples
            ]

            metrics = [
                ContextualPrecisionMetric(threshold=0.5, include_reason=True),
                AnswerRelevancyMetric(threshold=0.5, include_reason=True),
                FaithfulnessMetric(threshold=0.5, include_reason=True),
            ]

            eval_results = deepeval_evaluate(test_cases=test_cases, metrics=metrics)

            # Aggregate scores by metric name across all test cases
            metric_scores: dict[str, list[float]] = {
                "contextual_precision": [],
                "answer_relevancy": [],
                "faithfulness": [],
            }

            for tc_result in eval_results:
                for metric_result in tc_result.metrics_data:
                    name = metric_result.name.lower().replace(" ", "_")
                    if "precision" in name:
                        metric_scores["contextual_precision"].append(metric_result.score or 0.0)
                    elif "relevancy" in name or "relevance" in name:
                        metric_scores["answer_relevancy"].append(metric_result.score or 0.0)
                    elif "faithfulness" in name:
                        metric_scores["faithfulness"].append(metric_result.score or 0.0)

            def _avg(vals: list[float]) -> float:
                return sum(vals) / len(vals) if vals else 0.0

            result.retrieval_correctness = _avg(metric_scores["contextual_precision"])
            result.answer_correctness = _avg(metric_scores["answer_relevancy"])
            result.faithfulness = _avg(metric_scores["faithfulness"])

            logger.info(
                "DeepEval evaluation complete",
                extra={
                    "retrieval_correctness": result.retrieval_correctness,
                    "answer_correctness": result.answer_correctness,
                    "faithfulness": result.faithfulness,
                    "sample_count": len(samples),
                },
            )

            # Instrument Prometheus
            self._record_deepeval_metrics(result)
            EVAL_RUNS_TOTAL.labels(eval_type="deepeval", status="success").inc()

            # Log to MLflow
            if self._mlflow:
                await self._mlflow.log_deepeval_run(
                    result=result,
                    experiment_name=experiment_name,
                    tags=run_tags or {},
                    duration=time.perf_counter() - start,
                )

        except ImportError:
            msg = "deepeval package not installed. Install with: pip install deepeval"
            logger.warning(msg)
            result.error = msg
            EVAL_RUNS_TOTAL.labels(eval_type="deepeval", status="error").inc()
        except Exception as e:
            msg = f"DeepEval evaluation failed: {e}"
            logger.error(msg, exc_info=True)
            result.error = msg
            EVAL_RUNS_TOTAL.labels(eval_type="deepeval", status="error").inc()

        return result

    # ── Combined Evaluation ───────────────────────────────────────────────────

    async def evaluate(
        self,
        samples: list[RAGSample],
        experiment_name: str = "chronos-full-eval",
        config: Optional[dict[str, Any]] = None,
        run_tags: Optional[dict[str, str]] = None,
    ) -> EvaluationResult:
        """
        Run both RAGAS and DeepEval evaluation pipelines sequentially.
        Returns a combined EvaluationResult with all metrics.
        """
        start = time.perf_counter()

        ragas_result = await self.evaluate_ragas(
            samples=samples,
            experiment_name=f"{experiment_name}-ragas",
            run_tags=run_tags,
        )

        deepeval_result = await self.evaluate_deepeval(
            samples=samples,
            experiment_name=f"{experiment_name}-deepeval",
            run_tags=run_tags,
        )

        return EvaluationResult(
            ragas=ragas_result,
            deepeval=deepeval_result,
            config=config or {},
            duration_seconds=time.perf_counter() - start,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _build_ragas_llm(self) -> Optional[Any]:
        """
        Construct a RAGAS-compatible LLM wrapper for the local vLLM endpoint.
        Returns None if ragas is not installed or no LLM URL configured.
        """
        if not self._llm_api_url:
            return None
        try:
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                openai_api_base=self._llm_api_url,
                openai_api_key=self._llm_api_key or "mock-key",
                model_name=self._llm_model or "meta-llama/Meta-Llama-3.1-8B-Instruct",
                temperature=0.0,
            )
        except ImportError:
            return None

    def _record_ragas_metrics(self, result: RAGASResult) -> None:
        """Push RAGAS scores to Prometheus histograms."""
        EVAL_RAGAS_SCORE.labels(metric="context_precision").observe(result.context_precision)
        EVAL_RAGAS_SCORE.labels(metric="context_recall").observe(result.context_recall)
        EVAL_RAGAS_SCORE.labels(metric="faithfulness").observe(result.faithfulness)
        EVAL_RAGAS_SCORE.labels(metric="answer_relevancy").observe(result.answer_relevancy)

    def _record_deepeval_metrics(self, result: DeepEvalResult) -> None:
        """Push DeepEval scores to Prometheus histograms."""
        EVAL_DEEPEVAL_SCORE.labels(metric="retrieval_correctness").observe(result.retrieval_correctness)
        EVAL_DEEPEVAL_SCORE.labels(metric="answer_correctness").observe(result.answer_correctness)
        EVAL_DEEPEVAL_SCORE.labels(metric="faithfulness").observe(result.faithfulness)
