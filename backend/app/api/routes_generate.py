"""Generation API endpoints: text, image, multimodal, deduplication, and job status polling."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.rate_limit import limiter
from app.core.redis_client import redis_manager
from app.database.session import get_db
from app.models.entities import Campaign, GeneratedAsset, GenerationRequest
from app.schemas.generation import (
    CampaignGenerateRequest,
    GenerationResponse,
    ImageModalityResult,
    TextModalityResult,
)
from app.services.campaign_orchestrator import campaign_orchestrator
from app.workers.image_worker import dispatch_image_job

router = APIRouter(prefix="/generate", tags=["Generation"])


@router.post("/text", response_model=GenerationResponse)
@limiter.limit("30/minute")
async def generate_text_campaign(
    request: Request,
    payload: CampaignGenerateRequest,
    bypass_cache: bool = False,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> GenerationResponse:
    """Generate personalized marketing copy using Customer Context + RAG + Llama."""
    _ = request
    return await campaign_orchestrator.execute_generation(
        db=db,
        request=payload,
        modality="text",
        bypass_cache=bypass_cache,
        idempotency_key=idempotency_key,
    )


@router.post("/image", response_model=GenerationResponse)
@limiter.limit("20/minute")
async def generate_image_campaign(
    request: Request,
    payload: CampaignGenerateRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> GenerationResponse:
    """Generate personalized campaign visual via SDXL (sync or background worker)."""
    _ = request
    return await campaign_orchestrator.execute_generation(
        db=db,
        request=payload,
        modality="image",
        idempotency_key=idempotency_key,
        background_task_dispatcher=dispatch_image_job,
    )


@router.post("/multimodal", response_model=GenerationResponse)
@limiter.limit("20/minute")
async def generate_multimodal_campaign(
    request: Request,
    payload: CampaignGenerateRequest,
    bypass_cache: bool = False,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> GenerationResponse:
    """Coordinate personalized text + SDXL image generation with partial-success support."""
    _ = request
    return await campaign_orchestrator.execute_generation(
        db=db,
        request=payload,
        modality="multimodal",
        bypass_cache=bypass_cache,
        idempotency_key=idempotency_key,
        background_task_dispatcher=dispatch_image_job,
    )


@router.get("/{request_id}", response_model=GenerationResponse)
def get_generation_status(
    request_id: str,
    db: Session = Depends(get_db),
) -> GenerationResponse:
    """Retrieve status, generated modalities, and latency breakdown for a generation request."""
    gen_req = db.query(GenerationRequest).filter(GenerationRequest.request_id == request_id).first()
    if not gen_req:
        cached = redis_manager.get_job_status(request_id)
        if not cached:
            raise NotFoundError(f"Generation request '{request_id}' was not found.")
        raise NotFoundError(f"Generation request '{request_id}' was not found in database.")

    campaign: Campaign = gen_req.campaign
    text_asset = (
        db.query(GeneratedAsset)
        .filter(GeneratedAsset.request_pk == gen_req.id, GeneratedAsset.asset_type == "text")
        .first()
    )
    image_asset = (
        db.query(GeneratedAsset)
        .filter(GeneratedAsset.request_pk == gen_req.id, GeneratedAsset.asset_type == "image")
        .first()
    )

    text_res = None
    if gen_req.text_status != "skipped":
        content = text_asset.content_json if text_asset and text_asset.content_json else {}
        model_parts = (gen_req.text_model or "").split("/", 1)
        text_provider = model_parts[0] if len(model_parts) == 2 else None
        text_model = model_parts[1] if len(model_parts) == 2 else gen_req.text_model
        text_res = TextModalityResult(
            status=gen_req.text_status,
            headline=content.get("headline") or campaign.headline,
            description=content.get("description") or campaign.description,
            call_to_action=content.get("call_to_action") or campaign.call_to_action,
            hashtags=content.get("hashtags") or (campaign.hashtags or []),
            reasoning_summary=content.get("reasoning_summary") or campaign.reasoning_summary,
            model_provider=text_provider,
            model_used=text_model,
            latency_ms=gen_req.text_latency_ms,
            error=gen_req.text_error,
        )

    image_res = None
    if gen_req.image_status != "skipped":
        img_parts = (gen_req.image_model or "").split("/", 1)
        img_provider = img_parts[0] if len(img_parts) == 2 else None
        img_model = img_parts[1] if len(img_parts) == 2 else gen_req.image_model
        image_res = ImageModalityResult(
            status=gen_req.image_status,
            image_url=image_asset.public_url if image_asset else campaign.image_url,
            prompt_used=image_asset.prompt_used if image_asset else None,
            model_provider=img_provider,
            model_used=img_model,
            width=image_asset.width if image_asset else None,
            height=image_asset.height if image_asset else None,
            latency_ms=gen_req.image_latency_ms,
            error=gen_req.image_error,
        )

    return GenerationResponse(
        request_id=gen_req.request_id,
        campaign_id=campaign.campaign_id,
        customer_id=campaign.customer_id_ref,
        modality=gen_req.modality,  # type: ignore[arg-type]
        status=gen_req.status,
        text=text_res,
        image=image_res,
        rag_chunks_used=gen_req.rag_chunks_used,
        cache_hit=gen_req.cache_hit,
        api_latency_ms=gen_req.api_latency_ms or 0.0,
        text_latency_ms=gen_req.text_latency_ms,
        image_latency_ms=gen_req.image_latency_ms,
        total_latency_ms=gen_req.total_latency_ms or 0.0,
        created_at=gen_req.created_at,
    )
