"""Sentence-Transformers embedding service with caching and thread-safe lazy loading."""

import hashlib
import threading
from typing import Dict, List, Optional

import numpy as np

from app.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.redis_client import redis_manager

logger = get_logger(__name__)


class EmbeddingService:
    """Generates normalized dense embeddings using all-MiniLM-L6-v2."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._model = None
        self._lock = threading.Lock()
        self._dimension: int = 384
        self._load_error: Optional[str] = None

    def _load_model(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model: %s", self.settings.embedding_model_name)
                self._model = SentenceTransformer(self.settings.embedding_model_name)
                dim = self._model.get_sentence_embedding_dimension()
                if dim:
                    self._dimension = int(dim)
                self._load_error = None
                logger.info("Embedding model loaded (dim=%s)", self._dimension)
            except Exception as exc:
                self._load_error = str(exc)
                logger.error("Failed to load embedding model %s: %s", self.settings.embedding_model_name, exc)
                raise

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def is_ready(self) -> bool:
        return self._model is not None

    @property
    def status_detail(self) -> Dict[str, object]:
        return {
            "model_name": self.settings.embedding_model_name,
            "loaded": self._model is not None,
            "dimension": self._dimension,
            "error": self._load_error,
        }

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        """Encode a batch of texts into L2-normalized float32 embeddings."""
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)

        self._load_model()
        assert self._model is not None

        vectors = self._model.encode(
            texts,
            batch_size=32,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        """Embed a single query string, caching normalized vector in Redis when available."""
        cleaned = query.strip()
        cache_key = f"dmps:emb:{hashlib.sha256(cleaned.encode('utf-8')).hexdigest()}"
        cached = redis_manager.get_json(cache_key)
        if isinstance(cached, list) and len(cached) == self._dimension:
            return np.asarray([cached], dtype=np.float32)

        vec = self.embed_texts([cleaned])
        if vec.shape[0] == 1:
            redis_manager.set_json(cache_key, vec[0].tolist(), ttl_seconds=3600)
        return vec


embedding_service = EmbeddingService()
