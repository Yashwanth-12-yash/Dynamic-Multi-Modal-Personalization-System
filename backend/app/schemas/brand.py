"""Brand document and RAG search schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

DocumentCategory = Literal[
    "brand_guidelines",
    "brand_tone",
    "marketing_rules",
    "product_descriptions",
    "campaign_examples",
    "company_slogans",
    "restricted_phrases",
]

IngestionStatus = Literal["pending", "processing", "completed", "failed"]


class BrandDocumentResponse(BaseModel):
    id: int
    document_id: str
    brand_name: str
    title: str
    filename: str
    file_type: str
    file_size_bytes: int
    document_category: str
    ingestion_status: IngestionStatus
    chunk_count: int
    error_message: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class BrandChunkHit(BaseModel):
    chunk_id: str
    document_id: str
    brand_name: str
    document_category: str
    title: str
    similarity_score: float
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BrandSearchResponse(BaseModel):
    query: str
    brand_name: Optional[str] = None
    faiss_available: bool
    total_hits: int
    results: List[BrandChunkHit]
