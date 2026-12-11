"""Persistent FAISS vector store and metadata-filtered brand knowledge retriever."""

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np

from app.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.redis_client import redis_manager
from app.rag.embeddings import EmbeddingService, embedding_service
from app.rag.ingestion import DocumentChunk
from app.schemas.brand import BrandChunkHit

logger = get_logger(__name__)


class FaissBrandRetriever:
    """Thread-safe persistent FAISS index with brand-isolated metadata filtering."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        embedder: Optional[EmbeddingService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or embedding_service
        self._lock = threading.RLock()
        self._index: Optional[faiss.IndexFlatIP] = None
        self._chunks: List[Dict[str, Any]] = []
        self._available: bool = False
        self._last_error: Optional[str] = None

    @property
    def index_file(self) -> Path:
        return self.settings.faiss_path / "brand_knowledge.index"

    @property
    def metadata_file(self) -> Path:
        return self.settings.faiss_path / "brand_chunks.json"

    @property
    def is_available(self) -> bool:
        return self._available and self._index is not None

    @property
    def total_vectors(self) -> int:
        return int(self._index.ntotal) if self._index is not None else 0

    @property
    def status_detail(self) -> Dict[str, Any]:
        return {
            "available": self.is_available,
            "total_vectors": self.total_vectors,
            "total_chunks": len(self._chunks),
            "index_path": str(self.index_file),
            "error": self._last_error,
        }

    def initialize(self) -> bool:
        """Load persisted FAISS index and chunk metadata on application startup."""
        with self._lock:
            try:
                self.settings.faiss_path.mkdir(parents=True, exist_ok=True)
                if self.index_file.exists() and self.metadata_file.exists():
                    self._index = faiss.read_index(str(self.index_file))
                    with self.metadata_file.open("r", encoding="utf-8") as fh:
                        self._chunks = json.load(fh)
                    if self._index.ntotal != len(self._chunks):
                        logger.warning(
                            "FAISS index count (%d) != chunk metadata (%d); resetting empty index.",
                            self._index.ntotal,
                            len(self._chunks),
                        )
                        self._create_empty_index()
                    logger.info("Loaded FAISS index with %d vectors.", self._index.ntotal)
                else:
                    self._create_empty_index()
                    self._persist_unlocked()
                    logger.info("Initialized new empty FAISS index at %s", self.index_file)
                self._available = True
                self._last_error = None
                return True
            except Exception as exc:
                self._available = False
                self._last_error = str(exc)
                logger.error("Failed to initialize FAISS store: %s", exc)
                return False

    def _create_empty_index(self) -> None:
        self._index = faiss.IndexFlatIP(self.embedder.dimension)
        self._chunks = []

    def _persist_unlocked(self) -> None:
        if self._index is None:
            return
        self.settings.faiss_path.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(self.index_file))
        with self.metadata_file.open("w", encoding="utf-8") as fh:
            json.dump(self._chunks, fh, ensure_ascii=False, indent=2)

    def add_chunks(self, chunks: List[DocumentChunk]) -> int:
        """Embed and persist document chunks into FAISS."""
        if not chunks:
            return 0
        with self._lock:
            if not self.is_available:
                if not self.initialize():
                    raise RuntimeError(f"FAISS store unavailable: {self._last_error}")

            texts = [chunk.content for chunk in chunks]
            vectors = self.embedder.embed_texts(texts)
            if self._index is None:
                self._create_empty_index()
            assert self._index is not None

            # Ensure existing index doesn't contain stale chunks for same document_id
            doc_ids = {c.document_id for c in chunks}
            if any(item["document_id"] in doc_ids for item in self._chunks):
                for doc_id in doc_ids:
                    self._remove_document_unlocked(doc_id)

            self._index.add(vectors)
            for chunk in chunks:
                self._chunks.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "brand_name": chunk.brand_name,
                        "document_category": chunk.document_category,
                        "title": chunk.title,
                        "filename": chunk.filename,
                        "chunk_index": chunk.chunk_index,
                        "content": chunk.content,
                        "metadata": chunk.metadata,
                    }
                )
            self._persist_unlocked()
            # Cache validated brand summary per brand in Redis for FAISS-unavailable fallback
            brands = {c.brand_name for c in chunks}
            for brand in brands:
                self._cache_brand_context_unlocked(brand)
            return len(chunks)

    def _remove_document_unlocked(self, document_id: str) -> int:
        remaining = [c for c in self._chunks if c["document_id"] != document_id]
        removed = len(self._chunks) - len(remaining)
        if removed == 0:
            return 0

        self._create_empty_index()
        assert self._index is not None
        if remaining:
            vectors = self.embedder.embed_texts([c["content"] for c in remaining])
            self._index.add(vectors)
            self._chunks = remaining
        else:
            self._chunks = []
        self._persist_unlocked()
        return removed

    def remove_document(self, document_id: str) -> int:
        """Remove all chunks belonging to a deleted brand document and rebuild index."""
        with self._lock:
            if not self.is_available:
                self.initialize()
            return self._remove_document_unlocked(document_id)

    def _cache_brand_context_unlocked(self, brand_name: str) -> None:
        brand_chunks = [
            c for c in self._chunks if c["brand_name"].strip().lower() == brand_name.strip().lower()
        ][:6]
        if brand_chunks:
            redis_manager.set_json(
                f"dmps:brand_ctx:{brand_name.strip().lower()}",
                brand_chunks,
                ttl_seconds=3600,
            )

    def search(
        self,
        query: str,
        brand_name: Optional[str] = None,
        document_category: Optional[str] = None,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
    ) -> List[BrandChunkHit]:
        """Search FAISS with optional brand & category metadata filtering."""
        k = top_k or self.settings.rag_top_k
        threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else self.settings.rag_similarity_threshold
        )

        with self._lock:
            if not self.is_available:
                # Scenario 4: FAISS unavailable -> check validated cached brand context in Redis
                if brand_name:
                    cached = redis_manager.get_json(f"dmps:brand_ctx:{brand_name.strip().lower()}")
                    if isinstance(cached, list):
                        return [
                            BrandChunkHit(
                                chunk_id=item["chunk_id"],
                                document_id=item["document_id"],
                                brand_name=item["brand_name"],
                                document_category=item["document_category"],
                                title=item["title"],
                                similarity_score=0.5,
                                content=item["content"],
                                metadata={**item.get("metadata", {}), "source": "redis_fallback_cache"},
                            )
                            for item in cached[:k]
                        ]
                return []

            if self._index is None or self._index.ntotal == 0:
                return []

            query_vec = self.embedder.embed_query(query)
            # Oversample when filtering by brand/category so we still find top_k matching hits
            search_k = min(max(k * 6, 20), self._index.ntotal)
            scores, indices = self._index.search(np.asarray(query_vec, dtype=np.float32), search_k)

            hits: List[BrandChunkHit] = []
            norm_brand = brand_name.strip().lower() if brand_name else None
            norm_cat = document_category.strip().lower() if document_category else None

            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self._chunks):
                    continue
                if float(score) < threshold:
                    continue
                chunk = self._chunks[idx]
                if norm_brand and chunk["brand_name"].strip().lower() != norm_brand:
                    continue
                if norm_cat and chunk["document_category"].strip().lower() != norm_cat:
                    continue
                hits.append(
                    BrandChunkHit(
                        chunk_id=chunk["chunk_id"],
                        document_id=chunk["document_id"],
                        brand_name=chunk["brand_name"],
                        document_category=chunk["document_category"],
                        title=chunk["title"],
                        similarity_score=round(float(score), 4),
                        content=chunk["content"],
                        metadata=chunk.get("metadata", {}),
                    )
                )
                if len(hits) >= k:
                    break
            return hits


brand_retriever = FaissBrandRetriever()
