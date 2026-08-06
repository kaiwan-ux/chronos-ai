from pydantic import BaseModel
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Optional
from src.core.config import settings
from src.core.metrics import (
    LLM_REQUEST_LATENCY_SECONDS,
    LLM_REQUESTS_TOTAL,
    LLM_STREAM_CHUNKS_TOTAL,
    LLM_TOKENS_GENERATED_TOTAL,
)
from src.infrastructure.llm.openai_client import OpenAICompatibleClient

logger = logging.getLogger("chronos.application.generation_service")


class GenerationService:
    """
    Application-level service managing connections to the LLM backend (vLLM).
    Exposes simple interfaces for chat completion generation.
    Phase 7: Instrumented with Prometheus metrics for latency and token tracking.
    """

    def __init__(self, client: OpenAICompatibleClient = None) -> None:
        self._client = client or OpenAICompatibleClient()

    async def generate(
        self,
        messages: List[Dict[str, str]],
        model: str = settings.LLM_MODEL,
        temperature: float = settings.LLM_TEMPERATURE,
        max_tokens: int = settings.LLM_MAX_TOKENS,
    ) -> Dict[str, Any]:
        """
        Execute synchronous completions via OpenAI-compatible endpoint.
        """
        logger.info(f"Generating completion for model '{model}' with temperature={temperature}")
        start = time.perf_counter()
        try:
            result = await self._client.completions(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            duration = time.perf_counter() - start
            LLM_REQUEST_LATENCY_SECONDS.labels(model=model, request_type="sync").observe(duration)
            LLM_REQUESTS_TOTAL.labels(model=model, status="success").inc()
            # Track token usage if provided in the response
            usage = result.get("usage", {})
            completion_tokens = usage.get("completion_tokens", 0)
            if completion_tokens:
                LLM_TOKENS_GENERATED_TOTAL.labels(model=model).inc(completion_tokens)
            return result
        except Exception as e:
            LLM_REQUESTS_TOTAL.labels(model=model, status="error").inc()
            raise

    async def generate_stream(
        self,
        messages: List[Dict[str, str]],
        model: str = settings.LLM_MODEL,
        temperature: float = settings.LLM_TEMPERATURE,
        max_tokens: int = settings.LLM_MAX_TOKENS,
    ) -> AsyncGenerator[str, None]:
        """
        Execute streaming completions via OpenAI-compatible endpoint.
        """
        logger.info(f"Generating streaming completion for model '{model}'")
        start = time.perf_counter()
        first_token = True
        chunk_count = 0
        try:
            async for chunk in self._client.completions_stream(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                if first_token:
                    # Time to first token
                    LLM_REQUEST_LATENCY_SECONDS.labels(
                        model=model, request_type="stream"
                    ).observe(time.perf_counter() - start)
                    first_token = False
                chunk_count += 1
                LLM_STREAM_CHUNKS_TOTAL.labels(model=model).inc()
                yield chunk
            LLM_REQUESTS_TOTAL.labels(model=model, status="success").inc()
            LLM_TOKENS_GENERATED_TOTAL.labels(model=model).inc(chunk_count)
        except Exception:
            LLM_REQUESTS_TOTAL.labels(model=model, status="error").inc()
            raise

    async def generate_structured(
        self,
        messages: List[Dict[str, str]],
        response_model: type[BaseModel],
        model: str = settings.LLM_MODEL,
        temperature: float = 0.0,
        max_tokens: int = settings.LLM_MAX_TOKENS,
    ) -> Any:
        """
        Generate chat completion and validate using a Pydantic model.
        """
        logger.info(f"Generating structured completion for model '{model}' with schema: {response_model.__name__}")
        start = time.perf_counter()
        try:
            res = await self._client.completions(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            duration = time.perf_counter() - start
            LLM_REQUEST_LATENCY_SECONDS.labels(model=model, request_type="structured").observe(duration)
            LLM_REQUESTS_TOTAL.labels(model=model, status="success").inc()
            content = res["choices"][0]["message"]["content"]
            return response_model.model_validate_json(content)
        except Exception:
            LLM_REQUESTS_TOTAL.labels(model=model, status="error").inc()
            raise

