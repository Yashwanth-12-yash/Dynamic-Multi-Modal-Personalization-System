"""Application configuration powered by Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed environment settings for the personalization platform."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Dynamic Multi-Modal Personalization System"
    app_version: str = "1.0.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Security & Admin Auth
    secret_key: str = "dev-only-change-in-production-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 120
    admin_username: str = "admin"
    admin_password: str = "admin123"
    admin_api_key: str = "dev-admin-api-key"
    api_key_header: str = "X-API-Key"
    rate_limit_per_minute: int = 60
    max_upload_size_mb: int = 15

    # Database
    database_url: str = "mysql+pymysql://root:password@localhost:3306/dmps_db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False
    allow_sqlite_fallback: bool = False
    sqlite_fallback_url: str = "sqlite:///./data/dmps_dev.db"

    # Redis & Concurrency
    redis_enabled: bool = True
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    cache_ttl_seconds: int = 900
    max_concurrent_text_jobs: int = 4
    max_concurrent_image_jobs: int = 2
    queue_max_depth: int = 50

    # RAG & Embeddings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    faiss_index_dir: str = "./data/faiss_index"
    upload_dir: str = "./data/uploads"
    rag_chunk_size: int = 500
    rag_chunk_overlap: int = 80
    rag_top_k: int = 4
    rag_similarity_threshold: float = 0.25

    # LLM Text Generation
    llm_provider: Literal["ollama", "vllm", "groq", "huggingface", "openai_compatible"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_api_key: str = ""
    vllm_base_url: str = "http://localhost:8001/v1"
    vllm_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_api_key: str = ""
    hf_llm_base_url: str = "https://router.huggingface.co/v1"
    hf_api_token: str = ""
    remote_llm_base_url: str = "http://localhost:8001/v1"
    remote_llm_api_key: str = ""
    llm_primary_model: str = "llama3.1:8b"
    llm_fallback_model: str = "llama3.2:3b"
    llm_timeout_seconds: float = 45.0
    llm_max_retries: int = 2
    llm_temperature: float = 0.7
    llm_max_tokens: int = 600
    llm_enable_dev_template_fallback: bool = False

    # Image Generation
    image_provider: Literal["comfyui", "remote_sdxl", "huggingface_sdxl", "replicate_sdxl"] = "comfyui"
    comfyui_base_url: str = "http://127.0.0.1:8188"
    remote_sdxl_base_url: str = "http://localhost:7860"
    image_api_key: str = ""
    hf_sdxl_base_url: str = (
        "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-xl-base-1.0"
    )
    replicate_base_url: str = "https://api.replicate.com/v1"
    replicate_api_token: str = ""
    replicate_sdxl_version: str = (
        "c221b2b8ef527988fb59bf24a8b97c4561f1c671f73bd389f866bfb27c061316"
    )
    image_model_checkpoint: str = "sd_xl_base_1.0.safetensors"
    image_width: int = 1024
    image_height: int = 1024
    image_steps: int = 25
    image_cfg_scale: float = 7.0
    image_timeout_seconds: float = 120.0
    image_max_retries: int = 2
    generated_assets_dir: str = "../generated_assets"
    public_assets_base_url: str = "/assets"
    image_allow_synthetic_dev_test: bool = False

    # Monitoring
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"
    prometheus_enabled: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                import json

                return json.loads(raw)
            return [item.strip() for item in raw.split(",") if item.strip()]
        return list(value)  # type: ignore[arg-type]

    def resolve_path(self, configured_path: str) -> Path:
        path = Path(configured_path)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    @property
    def faiss_path(self) -> Path:
        return self.resolve_path(self.faiss_index_dir)

    @property
    def upload_path(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def generated_assets_path(self) -> Path:
        return self.resolve_path(self.generated_assets_dir)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
