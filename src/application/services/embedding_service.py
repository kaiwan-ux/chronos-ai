import logging
import threading
import time
from typing import List

from src.core.config import settings
from src.core.metrics import EMBEDDING_LATENCY_SECONDS

logger = logging.getLogger("chronos.application.embedding")


class EmbeddingService:
    """
    Handles dense vector embedding generation using the SentenceTransformer library.
    Loads models eagerly on initialization for better performance.
    """

    # Class-level cache to share model across instances
    _shared_model = None
    _model_lock = threading.Lock()

    def __init__(self) -> None:
        self._model_name = settings.EMBEDDING_MODEL
        # Eagerly load model on first instantiation
        self._ensure_model()

    def _ensure_model(self) -> None:
        """
        Eagerly initialize the model with class-level caching.
        Bypasses loading during tests to run test suites in milliseconds.
        """
        if EmbeddingService._shared_model is not None:
            return

        with EmbeddingService._model_lock:
            if EmbeddingService._shared_model is not None:
                return
            if settings.APP_ENV == "testing":
                logger.info("Using mock embedding model for testing env")
                return

            try:
                from sentence_transformers import SentenceTransformer

                logger.info(f"Loading SentenceTransformer: {self._model_name} (warm-up on startup)")
                EmbeddingService._shared_model = SentenceTransformer(
                    self._model_name,
                    device='cuda' if self._has_cuda() else 'cpu'
                )
                # Warm up the model with a dummy encoding
                EmbeddingService._shared_model.encode(["warm-up query"], show_progress_bar=False)
                logger.info(f"SentenceTransformer ready: {self._model_name}")
            except Exception as err:
                logger.error(f"Failed to load SentenceTransformer: {err}")
                raise RuntimeError(
                    f"Could not initialize embedding model: {err}"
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
        return EmbeddingService._shared_model

    def embed_query(self, query: str) -> List[float]:
        """
        Generate a single normalized dense vector embedding for a query.
        """
        self._ensure_model()

        if settings.APP_ENV == "testing":
            # Generate a deterministic, normalized 768-dim vector for tests
            import numpy as np

            rng = np.random.default_rng(hash(query) & 0xFFFFFFFF)
            vec = rng.random(768)
            norm = np.linalg.norm(vec)
            return (vec / norm).tolist()

        embeddings = self._model.encode([query], normalize_embeddings=True)
        return embeddings[0].tolist()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Batch generate normalized dense vectors for a list of document chunks.
        Uses batching and GPU acceleration if available.
        """
        if not texts:
            return []

        self._ensure_model()

        if settings.APP_ENV == "testing":
            import numpy as np

            results = []
            for text in texts:
                rng = np.random.default_rng(hash(text) & 0xFFFFFFFF)
                vec = rng.random(768)
                norm = np.linalg.norm(vec)
                results.append((vec / norm).tolist())
            return results

        start = time.perf_counter()
        # Use larger batch size for better throughput
        embeddings = self._model.encode(
            texts, 
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
            convert_to_numpy=True
        )
        EMBEDDING_LATENCY_SECONDS.observe(time.perf_counter() - start)
        return [emb.tolist() for emb in embeddings]
