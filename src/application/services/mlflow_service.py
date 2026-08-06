"""
MLflow Service — Application Layer (Phase 7)

Integrates MLflow experiment tracking into the Chronos AI platform.
Tracks:
  - Prompt versions and templates
  - Embedding model configurations
  - Reranker model configurations
  - Retrieval strategy parameters
  - LLM configurations (model, temperature, max_tokens)
  - RAGAS and DeepEval evaluation run results
  - Agent workflow observability metrics

MLflow is treated as an optional infrastructure dependency:
if MLFLOW_TRACKING_URI is not configured or the server is unreachable,
all operations degrade gracefully with a warning log.
"""

import logging
import time
from typing import Any, Optional

from src.core.config import settings

logger = logging.getLogger("chronos.application.mlflow_service")


class MLflowService:
    """
    Wraps MLflow tracking SDK with Chronos-specific helpers.
    All public methods are async-compatible (MLflow is sync internally,
    we run it synchronously inside the async event loop — it's fast I/O).
    """

    def __init__(self, tracking_uri: Optional[str] = None) -> None:
        self._tracking_uri = tracking_uri or settings.MLFLOW_TRACKING_URI
        self._initialized = False

    def _ensure_initialized(self) -> bool:
        """
        Lazy initialization of MLflow. Returns True if ready, False if unavailable.
        """
        if self._initialized:
            return True
        try:
            import mlflow

            mlflow.set_tracking_uri(self._tracking_uri)
            self._initialized = True
            logger.info(f"MLflow tracking initialized at: {self._tracking_uri}")
            return True
        except ImportError:
            logger.warning("mlflow package not installed. Install with: pip install mlflow")
            return False
        except Exception as e:
            logger.warning(f"MLflow initialization failed: {e}")
            return False

    # ── Experiment & Run Management ───────────────────────────────────────────

    def log_config_run(
        self,
        experiment_name: str,
        run_name: str,
        params: dict[str, Any],
        metrics: Optional[dict[str, float]] = None,
        tags: Optional[dict[str, str]] = None,
    ) -> Optional[str]:
        """
        Log a configuration run (e.g., a retrieval strategy change or model swap).
        Returns the MLflow run_id, or None if MLflow is unavailable.
        """
        if not self._ensure_initialized():
            return None
        try:
            import mlflow

            mlflow.set_experiment(experiment_name)
            with mlflow.start_run(run_name=run_name) as run:
                # Log all params
                for k, v in params.items():
                    mlflow.log_param(k, str(v)[:250])  # MLflow param value limit

                # Log metrics if provided
                if metrics:
                    for k, v in metrics.items():
                        mlflow.log_metric(k, float(v))

                # Log tags
                base_tags = {
                    "app_name": settings.APP_NAME,
                    "app_version": settings.APP_VERSION,
                    "environment": settings.APP_ENV,
                }
                if tags:
                    base_tags.update(tags)
                mlflow.set_tags(base_tags)

                run_id = run.info.run_id
                logger.info(f"MLflow run logged: {run_name} → run_id={run_id}")
                return run_id
        except Exception as e:
            logger.warning(f"MLflow config run logging failed: {e}")
            return None

    # ── RAGAS Evaluation Logging ──────────────────────────────────────────────

    async def log_ragas_run(
        self,
        result: Any,  # RAGASResult
        experiment_name: str = "chronos-ragas-eval",
        tags: Optional[dict[str, str]] = None,
        duration: float = 0.0,
    ) -> Optional[str]:
        """
        Log a RAGAS evaluation result as an MLflow run under the given experiment.
        """
        if not self._ensure_initialized():
            return None
        try:
            import mlflow

            mlflow.set_experiment(experiment_name)
            with mlflow.start_run(run_name=f"ragas-eval-{result.run_id[:8]}") as run:
                mlflow.log_metrics({
                    "context_precision": result.context_precision,
                    "context_recall": result.context_recall,
                    "faithfulness": result.faithfulness,
                    "answer_relevancy": result.answer_relevancy,
                    "overall_score": result.overall_score,
                    "sample_count": float(result.sample_count),
                    "duration_seconds": duration,
                })
                mlflow.log_params({
                    "eval_type": "ragas",
                    "embedding_model": settings.EMBEDDING_MODEL,
                    "reranker_model": settings.RERANKER_MODEL,
                    "llm_model": settings.LLM_MODEL,
                    "chunk_size": settings.CHUNK_SIZE,
                    "chunk_overlap": settings.CHUNK_OVERLAP,
                })
                base_tags = {
                    "app_version": settings.APP_VERSION,
                    "environment": settings.APP_ENV,
                }
                if tags:
                    base_tags.update(tags)
                mlflow.set_tags(base_tags)
                return run.info.run_id
        except Exception as e:
            logger.warning(f"MLflow RAGAS run logging failed: {e}")
            return None

    # ── DeepEval Logging ──────────────────────────────────────────────────────

    async def log_deepeval_run(
        self,
        result: Any,  # DeepEvalResult
        experiment_name: str = "chronos-deepeval-eval",
        tags: Optional[dict[str, str]] = None,
        duration: float = 0.0,
    ) -> Optional[str]:
        """
        Log a DeepEval result as an MLflow run.
        """
        if not self._ensure_initialized():
            return None
        try:
            import mlflow

            mlflow.set_experiment(experiment_name)
            with mlflow.start_run(run_name=f"deepeval-eval-{result.run_id[:8]}") as run:
                mlflow.log_metrics({
                    "retrieval_correctness": result.retrieval_correctness,
                    "answer_correctness": result.answer_correctness,
                    "faithfulness": result.faithfulness,
                    "overall_score": result.overall_score,
                    "sample_count": float(result.sample_count),
                    "duration_seconds": duration,
                })
                mlflow.log_params({
                    "eval_type": "deepeval",
                    "embedding_model": settings.EMBEDDING_MODEL,
                    "reranker_model": settings.RERANKER_MODEL,
                    "llm_model": settings.LLM_MODEL,
                    "llm_temperature": settings.LLM_TEMPERATURE,
                    "llm_max_tokens": settings.LLM_MAX_TOKENS,
                })
                base_tags = {
                    "app_version": settings.APP_VERSION,
                    "environment": settings.APP_ENV,
                }
                if tags:
                    base_tags.update(tags)
                mlflow.set_tags(base_tags)
                return run.info.run_id
        except Exception as e:
            logger.warning(f"MLflow DeepEval run logging failed: {e}")
            return None

    # ── Agent Observability Logging ───────────────────────────────────────────

    def log_agent_run(
        self,
        observability: dict[str, Any],
        query: str,
        experiment_name: str = "chronos-agent-runs",
    ) -> Optional[str]:
        """
        Log a single agent workflow execution to MLflow for analysis.
        """
        if not self._ensure_initialized():
            return None
        try:
            import mlflow

            mlflow.set_experiment(experiment_name)
            with mlflow.start_run(run_name="agent-run") as run:
                latencies = observability.get("latencies", {})
                metrics: dict[str, float] = {
                    "total_latency": float(observability.get("total_latency", 0.0) or 0.0),
                    "retries": float(observability.get("retries", 0)),
                    "reflection_count": float(observability.get("reflection_count", 0)),
                }
                for node_name, lat in latencies.items():
                    metrics[f"latency_{node_name}"] = float(lat)

                mlflow.log_metrics(metrics)
                mlflow.log_params({
                    "retrieval_strategy": observability.get("retrieval_strategy", "auto"),
                    "graph_fallback_triggered": str(
                        observability.get("graph_fallback_triggered", False)
                    ),
                    "node_order": ",".join(observability.get("node_order", [])),
                    "llm_model": settings.LLM_MODEL,
                    "embedding_model": settings.EMBEDDING_MODEL,
                })
                mlflow.set_tags({
                    "app_version": settings.APP_VERSION,
                    "environment": settings.APP_ENV,
                })
                return run.info.run_id
        except Exception as e:
            logger.warning(f"MLflow agent run logging failed: {e}")
            return None

    # ── Retrieval Strategy Configuration Tracking ─────────────────────────────

    def log_retrieval_config(
        self,
        strategy: str,
        dense_weight: float,
        keyword_weight: float,
        chunk_size: int,
        chunk_overlap: int,
        embedding_model: str,
        reranker_model: str,
        experiment_name: str = "chronos-retrieval-configs",
    ) -> Optional[str]:
        """
        Track a retrieval configuration change in MLflow.
        Call this when swapping embedding models, tuning weights, etc.
        """
        return self.log_config_run(
            experiment_name=experiment_name,
            run_name=f"retrieval-config-{strategy}",
            params={
                "strategy": strategy,
                "dense_weight": dense_weight,
                "keyword_weight": keyword_weight,
                "chunk_size": chunk_size,
                "chunk_overlap": chunk_overlap,
                "embedding_model": embedding_model,
                "reranker_model": reranker_model,
            },
            tags={"config_type": "retrieval"},
        )

    def log_llm_config(
        self,
        model: str,
        temperature: float,
        max_tokens: int,
        prompt_version: str,
        experiment_name: str = "chronos-llm-configs",
    ) -> Optional[str]:
        """
        Track an LLM configuration version in MLflow.
        Call this when changing prompt templates or model parameters.
        """
        return self.log_config_run(
            experiment_name=experiment_name,
            run_name=f"llm-config-{model.split('/')[-1]}",
            params={
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "prompt_version": prompt_version,
            },
            tags={"config_type": "llm"},
        )
