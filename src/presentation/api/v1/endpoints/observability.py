"""
Observability Endpoints — Presentation Layer (Phase 7)

Exposes:
  - GET /metrics  — Prometheus metrics scrape endpoint
  - GET /mlflow   — MLflow UI redirect / info
"""

import logging

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse, JSONResponse

from src.core.config import settings
from src.core.metrics import APP_INFO

logger = logging.getLogger("chronos.presentation.observability")
router = APIRouter()

# Publish app info metric once at module load
APP_INFO.info(
    {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
    }
)


@router.get(
    "/metrics",
    response_class=PlainTextResponse,
    include_in_schema=False,  # Hide from Swagger — this is for Prometheus only
    summary="Prometheus Metrics Scrape Endpoint",
)
async def prometheus_metrics() -> PlainTextResponse:
    """
    Exposes Prometheus metrics in text exposition format.
    Scraped by the Prometheus server at the configured scrape interval.
    """
    try:
        from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

        metrics_output = generate_latest()
        return PlainTextResponse(
            content=metrics_output,
            media_type=CONTENT_TYPE_LATEST,
        )
    except ImportError:
        return PlainTextResponse(
            content="# prometheus_client not installed\n",
            media_type="text/plain",
        )


@router.get(
    "/observability/status",
    summary="Observability Stack Status",
    description="Returns connection status of Prometheus and MLflow.",
    tags=["Evaluation & Observability"],
)
async def observability_status() -> JSONResponse:
    """
    Quick health check for the Phase 7 observability stack.
    """
    import httpx

    status_info: dict = {
        "prometheus_enabled": settings.PROMETHEUS_ENABLED,
        "mlflow_enabled": settings.MLFLOW_ENABLED,
        "mlflow_tracking_uri": settings.MLFLOW_TRACKING_URI,
        "eval_enabled": settings.EVAL_ENABLED,
        "components": {},
    }

    # Check MLflow reachability (non-blocking)
    if settings.MLFLOW_ENABLED:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{settings.MLFLOW_TRACKING_URI}/health")
                status_info["components"]["mlflow"] = (
                    "healthy" if resp.status_code == 200 else f"degraded ({resp.status_code})"
                )
        except Exception:
            status_info["components"]["mlflow"] = "unreachable"

    status_info["components"]["prometheus"] = (
        "enabled" if settings.PROMETHEUS_ENABLED else "disabled"
    )

    return JSONResponse(content=status_info)
