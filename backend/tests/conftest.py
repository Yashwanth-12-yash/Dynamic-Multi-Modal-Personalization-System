"""Pytest fixtures with isolated temporary SQLite DB, FAISS index, and deterministic test embedder."""

import hashlib
from pathlib import Path
from typing import Generator, List

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database.session import Base, db_manager, get_db
from app.main import create_app
from app.rag.embeddings import EmbeddingService
from app.rag.retriever import brand_retriever
from app.services.fallback import image_service_breaker, llm_fallback_breaker, llm_primary_breaker


class DeterministicTestEmbedder(EmbeddingService):
    """Fast deterministic 384-dim embedder for isolated unit tests (avoids network model downloads)."""

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        vecs = []
        for text in texts:
            vec = np.zeros(384, dtype=np.float32)
            for token in text.lower().split():
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % 384
                vec[idx] += 1.0
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
            vecs.append(vec)
        return np.asarray(vecs, dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        return self.embed_texts([query])


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_dmps.db"
    faiss_dir = tmp_path / "faiss_index"
    upload_dir = tmp_path / "uploads"
    assets_dir = tmp_path / "generated_assets"

    settings = get_settings()
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "faiss_index_dir", str(faiss_dir))
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr(settings, "generated_assets_dir", str(assets_dir))
    monkeypatch.setattr(settings, "redis_enabled", False)
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "llm_primary_model", "llama3.1:8b")
    monkeypatch.setattr(settings, "llm_fallback_model", "llama3.2:3b")
    monkeypatch.setattr(settings, "llm_enable_dev_template_fallback", False)
    monkeypatch.setattr(settings, "image_provider", "comfyui")
    monkeypatch.setattr(settings, "image_allow_synthetic_dev_test", False)
    monkeypatch.setattr(settings, "rag_similarity_threshold", 0.05)

    # Reset breakers
    llm_primary_breaker.reset()
    llm_fallback_breaker.reset()
    image_service_breaker.reset()

    db_manager.init_engine(f"sqlite:///{db_file}")
    Base.metadata.drop_all(bind=db_manager.engine)
    Base.metadata.create_all(bind=db_manager.engine)

    # Wire deterministic embedder into retriever
    brand_retriever.settings = settings
    brand_retriever.embedder = DeterministicTestEmbedder(settings)
    brand_retriever.initialize()
    return tmp_path


@pytest.fixture()
def client(isolated_env: Path) -> Generator[TestClient, None, None]:
    _ = isolated_env
    app = create_app()

    def _override_db():
        assert db_manager.SessionLocal is not None
        db = db_manager.SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as test_client:
        yield test_client
