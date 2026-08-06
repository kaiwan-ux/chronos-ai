import logging
import threading
import time
from typing import Any, Dict, List

from src.core.config import settings
from src.core.metrics import RERANKER_LATENCY_SECONDS

logger = logging.getLogger("chronos.application.reranker")


class RerankerService:
    """
    Reranks candidate documents using a Cross-Encoder model (BAAI/bge-reranker-base).
    Loads the model eagerly on initialization with class-level caching.
    """

    # Class-level cache to share model across instances
    _shared_model = None
    _model_lock = threading.Lock()

    def __init__(self) -> None:
        self._model_name = settings.RERANKER_MODEL
        # Eagerly load model on first instantiation
        self._ensure_model()

    def _ensure_model(self) -> None:
        """
        Eagerly initialize the Cross-Encoder model with class-level caching.
        Skips loading in test environments to keep pytest fast.
        """
        if RerankerService._shared_model is not None:
            return

        with RerankerService._model_lock:
            if RerankerService._shared_model is not None:
                return
            if settings.APP_ENV == "testing":
                logger.info("Using mock cross-encoder model for testing env")
                return

            try:
                from sentence_transformers import CrossEncoder

                logger.info(f"Loading CrossEncoder: {self._model_name} (warm-up on startup)")
                RerankerService._shared_model = CrossEncoder(
                    self._model_name,
                    device='cuda' if self._has_cuda() else 'cpu'
                )
                # Warm up the model
                RerankerService._shared_model.predict([["test query", "test document"]])
                logger.info(f"CrossEncoder ready: {self._model_name}")
            except Exception as err:
                logger.error(f"Failed to load CrossEncoder model: {err}")
                raise RuntimeError(
                    f"Could not initialize reranker model: {err}"
                ) from err

    def _has_cuda(self) -> bool:
        """Check if CUDA is available for GPU acceleration."""
        try:
            import torch
            return torch.cuda.is_available()
        except:
            return False

    @property
    def _model(self):
        """Access the shared model instance."""
        return RerankerService._shared_model

    def rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Reranks a query against a list of candidates, returning the top results.
        Adds a 'rerank_score' to each result dictionary and sorts descending.
        """
        if not candidates:
            return []

        self._ensure_model()

        # If testing, evaluate a mock overlap-based score
        if settings.APP_ENV == "testing":
            import numpy as np

            logger.debug(f"Executing mock rerank for {len(candidates)} items")
            reranked = []
            for item in candidates:
                # Simulate deterministic score based on character hash intersections
                intersection = set(query.lower().split()).intersection(
                    set(item["text"].lower().split())
                )
                score = 0.1 + (len(intersection) * 0.2) + (hash(item["text"]) % 100) * 0.001
                # Clip score to [-10.0, 10.0] range typical of cross encoders
                score = float(np.clip(score, -10.0, 10.0))

                item_copy = item.copy()
                item_copy["rerank_score"] = score
                reranked.append(item_copy)

            # Sort descending by rerank score
            reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
            return reranked[:limit]

        # Formulate query-document pairs
        pairs = [[query, c["text"]] for c in candidates]

        # Run cross-encoder inference with batching for better performance
        start = time.perf_counter()
        scores = self._model.predict(pairs, batch_size=32, show_progress_bar=False)
        RERANKER_LATENCY_SECONDS.observe(time.perf_counter() - start)

        reranked = []
        for idx, score in enumerate(scores):
            item = candidates[idx].copy()
            item["rerank_score"] = float(score)
            reranked.append(item)

        # Sort descending by rerank score
        reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
        return reranked[:limit]
