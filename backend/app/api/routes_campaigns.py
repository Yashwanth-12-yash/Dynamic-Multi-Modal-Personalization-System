"""Campaign history CRUD endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.entities import Campaign
from app.schemas.common import PaginatedResponse
from app.schemas.generation import (
    CampaignGenerateRequest,
    CampaignSaveRequest,
    CampaignSummaryResponse,
    GenerationResponse,
)
from app.services.campaign_orchestrator import campaign_orchestrator
from app.workers.image_worker import dispatch_image_job

router = APIRouter(prefix="/campaigns", tags=["Campaigns"])


def _to_campaign_response(c: Campaign) -> CampaignSummaryResponse:
    latest_req = c.requests[-1] if c.requests else None
    return CampaignSummaryResponse(
        id=c.id,
        campaign_id=c.campaign_id,
        customer_id_ref=c.customer_id_ref,
        customer_name_snapshot=c.customer_name_snapshot,
        brand_name=c.brand_name,
        product_name=c.product_name,
        product_description=c.product_description,
        campaign_type=c.campaign_type,
        target_audience=c.target_audience,
        campaign_objective=c.campaign_objective,
        preferred_tone=c.preferred_tone,
        content_language=c.content_language,
        modality=c.modality,
        status=c.status,
        headline=c.headline,
        description=c.description,
        call_to_action=c.call_to_action,
        hashtags=c.hashtags,
        reasoning_summary=c.reasoning_summary,
        image_url=c.image_url,
        is_saved=c.is_saved,
        total_latency_ms=c.total_latency_ms,
        latest_request_id=latest_req.request_id if latest_req else None,
        latest_text_model=latest_req.text_model if latest_req else None,
        latest_image_model=latest_req.image_model if latest_req else None,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.get("", response_model=PaginatedResponse[CampaignSummaryResponse])
def list_campaigns(
    search: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=32),
    modality: Optional[str] = Query(default=None, max_length=32),
    campaign_type: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CampaignSummaryResponse]:
    """List generated campaigns with search, filtering, and pagination."""
    query = db.query(Campaign)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Campaign.campaign_id.ilike(term),
                Campaign.customer_name_snapshot.ilike(term),
                Campaign.product_name.ilike(term),
                Campaign.brand_name.ilike(term),
                Campaign.headline.ilike(term),
            )
        )
    if status_filter:
        query = query.filter(Campaign.status == status_filter.strip().lower())
    if modality:
        query = query.filter(Campaign.modality == modality.strip().lower())
    if campaign_type:
        query = query.filter(Campaign.campaign_type == campaign_type.strip())

    total = query.count()
    items = (
        query.order_by(Campaign.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedResponse[CampaignSummaryResponse](
        items=[_to_campaign_response(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{campaign_id}", response_model=CampaignSummaryResponse)
def get_campaign(campaign_id: str, db: Session = Depends(get_db)) -> CampaignSummaryResponse:
    """Get full details for a single campaign."""
    campaign = db.query(Campaign).filter(Campaign.campaign_id == campaign_id).first()
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found.")
    return _to_campaign_response(campaign)


@router.patch("/{campaign_id}", response_model=CampaignSummaryResponse)
def update_campaign_save_state(
    campaign_id: str,
    payload: CampaignSaveRequest,
    db: Session = Depends(get_db),
) -> CampaignSummaryResponse:
    """Mark a campaign as saved or unsaved."""
    campaign = db.query(Campaign).filter(Campaign.campaign_id == campaign_id).first()
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found.")
    campaign.is_saved = payload.is_saved
    db.commit()
    db.refresh(campaign)
    return _to_campaign_response(campaign)


@router.post("/{campaign_id}/regenerate-image", response_model=GenerationResponse)
async def regenerate_campaign_image(
    campaign_id: str,
    async_image: bool = False,
    db: Session = Depends(get_db),
) -> GenerationResponse:
    """Regenerate the visual asset for an existing campaign while preserving its text copy."""
    campaign = db.query(Campaign).filter(Campaign.campaign_id == campaign_id).first()
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found.")

    req = CampaignGenerateRequest(
        customer_id=campaign.customer_id_ref,
        brand_name=campaign.brand_name,
        product_name=campaign.product_name,
        product_description=campaign.product_description,
        campaign_type=campaign.campaign_type,  # type: ignore[arg-type]
        target_audience=campaign.target_audience,
        campaign_objective=campaign.campaign_objective,
        preferred_tone=campaign.preferred_tone,  # type: ignore[arg-type]
        content_language=campaign.content_language,
        async_image=async_image,
        campaign_id=campaign.campaign_id,
        save_campaign=campaign.is_saved,
    )
    return await campaign_orchestrator.execute_generation(
        db=db,
        request=req,
        modality="image",
        bypass_cache=True,
        background_task_dispatcher=dispatch_image_job,
    )


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(campaign_id: str, db: Session = Depends(get_db)) -> None:
    """Delete a campaign and its associated request/asset records."""
    campaign = db.query(Campaign).filter(Campaign.campaign_id == campaign_id).first()
    if not campaign:
        raise NotFoundError(f"Campaign '{campaign_id}' was not found.")
    db.delete(campaign)
    db.commit()
