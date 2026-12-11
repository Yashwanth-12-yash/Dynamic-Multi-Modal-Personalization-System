"""Campaign generation, structured LLM output, and campaign history schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

CampaignType = Literal[
    "Product promotion",
    "New product launch",
    "Seasonal marketing",
    "Discount announcement",
    "Customer retention",
    "Brand awareness",
]

ToneOption = Literal["Professional", "Friendly", "Premium", "Exciting", "Minimalist"]
GenerationModality = Literal["text", "image", "multimodal"]


class StructuredMarketingText(BaseModel):
    """Strict structured JSON schema validated against LLM output."""

    headline: str = Field(..., min_length=4, max_length=240)
    description: str = Field(..., min_length=15, max_length=2000)
    call_to_action: str = Field(..., min_length=2, max_length=120)
    hashtags: List[str] = Field(default_factory=list, max_length=10)
    reasoning_summary: str = Field(..., min_length=5, max_length=600)


class CampaignGenerateRequest(BaseModel):
    customer_id: str = Field(..., min_length=1, max_length=64)
    brand_name: str = Field(default="Aether Audio", min_length=1, max_length=120)
    product_name: str = Field(..., min_length=2, max_length=200)
    product_description: str = Field(..., min_length=5, max_length=3000)
    campaign_type: CampaignType = "Product promotion"
    target_audience: str = Field(default="Tech-savvy consumers", min_length=2, max_length=120)
    campaign_objective: str = Field(..., min_length=4, max_length=1000)
    preferred_tone: ToneOption = "Premium"
    content_language: str = Field(default="English", min_length=2, max_length=32)
    async_image: bool = False
    campaign_id: Optional[str] = Field(default=None, max_length=64)
    save_campaign: bool = True


class TextModalityResult(BaseModel):
    status: str
    headline: Optional[str] = None
    description: Optional[str] = None
    call_to_action: Optional[str] = None
    hashtags: List[str] = Field(default_factory=list)
    reasoning_summary: Optional[str] = None
    model_provider: Optional[str] = None
    model_used: Optional[str] = None
    token_usage: Optional[Dict[str, Any]] = None
    latency_ms: Optional[float] = None
    error: Optional[str] = None


class ImageModalityResult(BaseModel):
    status: str
    image_url: Optional[str] = None
    prompt_used: Optional[str] = None
    model_provider: Optional[str] = None
    model_used: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    latency_ms: Optional[float] = None
    job_id: Optional[str] = None
    error: Optional[str] = None


class GenerationResponse(BaseModel):
    request_id: str
    campaign_id: str
    customer_id: str
    modality: GenerationModality
    status: str
    text: Optional[TextModalityResult] = None
    image: Optional[ImageModalityResult] = None
    brand_context_used: List[str] = Field(default_factory=list)
    rag_chunks_used: int = 0
    cache_hit: bool = False
    api_latency_ms: float = 0.0
    text_latency_ms: Optional[float] = None
    image_latency_ms: Optional[float] = None
    total_latency_ms: float = 0.0
    created_at: datetime


class CampaignSummaryResponse(BaseModel):
    id: int
    campaign_id: str
    customer_id_ref: str
    customer_name_snapshot: str
    brand_name: str
    product_name: str
    product_description: str
    campaign_type: str
    target_audience: str
    campaign_objective: str
    preferred_tone: str
    content_language: str
    modality: str
    status: str
    headline: Optional[str] = None
    description: Optional[str] = None
    call_to_action: Optional[str] = None
    hashtags: Optional[List[str]] = None
    reasoning_summary: Optional[str] = None
    image_url: Optional[str] = None
    is_saved: bool = True
    total_latency_ms: Optional[float] = None
    latest_request_id: Optional[str] = None
    latest_text_model: Optional[str] = None
    latest_image_model: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CampaignSaveRequest(BaseModel):
    is_saved: bool = True
