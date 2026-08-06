"""
Evaluation Endpoints — Presentation Layer (Phase 7)

Exposes REST endpoints for triggering RAGAS and DeepEval evaluation pipelines,
retrieving evaluation history, and managing evaluation samples.
"""

import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from src.application.services.evaluation_service import (
    EvaluationService,
    RAGSample,
)
from src.application.services.mlflow_service import MLflowService
from src.core.config import settings
from src.presentation.schemas import (
    EvalRunRequest,
    EvalRunResponse,
)

logger = logging.getLogger("chronos.presentation.evaluation")
router = APIRouter()


# ── Dependency Providers ──────────────────────────────────────────────────────


def get_mlflow_service() -> MLflowService:
    return MLflowService()


def get_evaluation_service(
    mlflow_service: MLflowService = Depends(get_mlflow_service),
) -> EvaluationService:
    return EvaluationService(
        mlflow_service=mlflow_service if settings.MLFLOW_ENABLED else None,
        llm_api_url=settings.LLM_API_URL,
        llm_api_key=settings.LLM_API_KEY,
        llm_model=settings.LLM_MODEL,
    )


# ── Background Evaluation Helper ──────────────────────────────────────────────


async def _run_evaluation_background(
    eval_service: EvaluationService,
    samples: list[RAGSample],
    experiment_name: str,
    eval_type: str,
) -> None:
    """Background task runner for evaluation pipelines."""
    try:
        if eval_type == "ragas":
            await eval_service.evaluate_ragas(
                samples=samples,
                experiment_name=experiment_name,
            )
        elif eval_type == "deepeval":
            await eval_service.evaluate_deepeval(
                samples=samples,
                experiment_name=experiment_name,
            )
        else:
            await eval_service.evaluate(
                samples=samples,
                experiment_name=experiment_name,
            )
    except Exception as e:
        logger.error(f"Background evaluation failed: {e}", exc_info=True)


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post(
    "/evaluation/run",
    response_model=EvalRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger Evaluation Pipeline",
    description=(
        "Submits a batch of RAG samples for evaluation using RAGAS and/or DeepEval. "
        "Evaluation runs asynchronously in the background. "
        "Results are streamed to Prometheus metrics and MLflow."
    ),
    tags=["Evaluation & Observability"],
)
async def trigger_evaluation(
    payload: EvalRunRequest,
    background_tasks: BackgroundTasks,
    eval_service: EvaluationService = Depends(get_evaluation_service),
) -> EvalRunResponse:
    if not settings.EVAL_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Evaluation pipeline is disabled. Set EVAL_ENABLED=true to enable.",
        )

    samples = [
        RAGSample(
            question=s.question,
            answer=s.answer,
            contexts=s.contexts,
            ground_truth=s.ground_truth or "",
        )
        for s in payload.samples
    ]

    if len(samples) < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one evaluation sample is required.",
        )

    # If synchronous flag set, run inline and return results
    if payload.synchronous:
        try:
            result = await eval_service.evaluate(
                samples=samples,
                experiment_name=payload.experiment_name or "chronos-eval",
                config={"eval_type": payload.eval_type, "sample_count": len(samples)},
            )
            return EvalRunResponse(
                status="completed",
                message=f"Evaluation completed synchronously over {len(samples)} samples.",
                sample_count=len(samples),
                experiment_name=payload.experiment_name or "chronos-eval",
                ragas_scores={
                    "context_precision": result.ragas.context_precision,
                    "context_recall": result.ragas.context_recall,
                    "faithfulness": result.ragas.faithfulness,
                    "answer_relevancy": result.ragas.answer_relevancy,
                    "overall_score": result.ragas.overall_score,
                } if not result.ragas.error else {"error": result.ragas.error},
                deepeval_scores={
                    "retrieval_correctness": result.deepeval.retrieval_correctness,
                    "answer_correctness": result.deepeval.answer_correctness,
                    "faithfulness": result.deepeval.faithfulness,
                    "overall_score": result.deepeval.overall_score,
                } if not result.deepeval.error else {"error": result.deepeval.error},
                duration_seconds=result.duration_seconds,
            )
        except Exception as e:
            logger.error(f"Synchronous evaluation failed: {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Evaluation failed: {str(e)}",
            )

    # Otherwise submit to background
    background_tasks.add_task(
        _run_evaluation_background,
        eval_service=eval_service,
        samples=samples,
        experiment_name=payload.experiment_name or "chronos-eval",
        eval_type=payload.eval_type or "both",
    )

    return EvalRunResponse(
        status="submitted",
        message=f"Evaluation submitted for {len(samples)} samples. Results will be available in Prometheus and MLflow.",
        sample_count=len(samples),
        experiment_name=payload.experiment_name or "chronos-eval",
    )
