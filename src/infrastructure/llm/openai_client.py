import json
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional
import httpx
from src.core.config import settings

logger = logging.getLogger("chronos.infrastructure.llm.openai_client")


class OpenAICompatibleClient:
    """
    OpenAI-compatible client wrapper built on top of HTTPX AsyncClient.
    Connects to OpenAI-compliant endpoint (e.g. vLLM) for completions and streaming.
    """

    _shared_http_client: httpx.AsyncClient | None = None

    def __init__(self) -> None:
        self._base_url = settings.LLM_API_URL.rstrip("/")
        self._api_key = settings.LLM_API_KEY

    @classmethod
    def _http_client(cls) -> httpx.AsyncClient:
        """Reuse connections so every token request does not repeat TLS setup."""
        if cls._shared_http_client is None or cls._shared_http_client.is_closed:
            cls._shared_http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, read=90.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return cls._shared_http_client

    @staticmethod
    def _response_error(response: httpx.Response) -> str:
        """Return a useful provider error without exposing request credentials."""
        try:
            payload = response.json()
            detail = payload.get("error", {}).get("message") or payload.get("detail")
        except Exception:
            detail = None
        return detail or f"HTTP {response.status_code} {response.reason_phrase}"

    def _get_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def completions(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Execute a standard synchronous chat completion request.
        """
        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if response_format:
            payload["response_format"] = response_format

        # Log payload size for debugging
        import sys
        payload_size = sys.getsizeof(json.dumps(payload))
        logger.info(f"Completion request to {url}, payload size: {payload_size} bytes, model: {model}")

        try:
            response = await self._http_client().post(
                url, json=payload, headers=self._get_headers()
            )
            if not response.is_success:
                error_msg = self._response_error(response)
                logger.error(f"LLM API completion failed: {error_msg}, Response: {response.text[:500]}")
                raise RuntimeError(error_msg)
            return response.json()
        except httpx.TimeoutException as te:
            logger.error(f"LLM API timeout: {te}")
            raise RuntimeError(f"LLM API timeout - request took too long. Try reducing context size.") from te
        except httpx.ConnectError as ce:
            logger.error(f"LLM API connection error: {ce}")
            raise RuntimeError(f"Cannot connect to LLM API at {self._base_url}. Check if the service is running.") from ce
        except Exception as e:
            logger.error(f"LLM API completion request failed: {type(e).__name__}: {e}")
            if isinstance(e, RuntimeError):
                raise
            raise RuntimeError(f"LLM API completion request failed: {e}") from e

    async def completions_stream(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> AsyncGenerator[str, None]:
        """
        Execute a streaming chat completion request yielding incremental text chunks.
        """
        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        headers = self._get_headers()
        
        # Log payload size for debugging
        import sys
        payload_size = sys.getsizeof(json.dumps(payload))
        logger.info(f"Streaming request to {url}, payload size: {payload_size} bytes, model: {model}")

        try:
            async with self._http_client().stream(
                "POST", url, json=payload, headers=headers
            ) as response:
                if not response.is_success:
                    error_body = await response.aread()
                    error_msg = self._response_error(response)
                    logger.error(f"LLM API streaming failed: {error_msg}, Body: {error_body.decode('utf-8')[:500]}")
                    raise RuntimeError(f"{error_msg}")
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    if line.startswith("data:"):
                        data_str = line[len("data:"):].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError as je:
                            logger.debug(f"Ignoring malformed LLM stream line: {line[:100]}")
                            continue
                        choice = (chunk.get("choices") or [{}])[0]
                        delta = choice.get("delta") or {}
                        content = delta.get("content", "")
                        if content:
                            yield content
        except httpx.TimeoutException as te:
            logger.error(f"LLM API timeout: {te}")
            raise RuntimeError(f"LLM API timeout - request took too long. Try reducing context size.") from te
        except httpx.ConnectError as ce:
            logger.error(f"LLM API connection error: {ce}")
            raise RuntimeError(f"Cannot connect to LLM API at {self._base_url}. Check if the service is running.") from ce
        except Exception as e:
            logger.error(f"LLM API completion streaming failed: {type(e).__name__}: {e}")
            if isinstance(e, RuntimeError):
                raise
            raise RuntimeError(f"LLM API completion streaming failed: {e}") from e
