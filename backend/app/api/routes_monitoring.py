"""Health, dashboard analytics, and real-time monitoring endpoints."""

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.redis_client import redis_manager
from app.database.session import db_manager, get_db
from app.models.entities import (
    BrandDocument,
    Campaign,
    Customer,
    GeneratedAsset,
    GenerationRequest,
    SystemLog,
)
from app.rag.embeddings import embedding_service
from app.rag.retriever import brand_retriever
from app.schemas.monitoring import (
    DailyCampaignMetric,
    DashboardStatsResponse,
    HealthResponse,
    MonitoringOverviewResponse,
    SystemErrorEntry,
)
from app.services.image_generator import image_generator
from app.services.text_generator import text_generator
from app.workers.image_worker import async_image_queue

router = APIRouter(tags=["Monitoring & Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Live dependency health status for Database, Redis, FAISS, LLM, and Image Service."""
    db_ok = db_manager.verify_connection()
    redis_info = redis_manager.status_detail
    faiss_info = {**brand_retriever.status_detail, "embeddings": embedding_service.status_detail}
    llm_info, image_info = await asyncio.gather(
        text_generator.check_health(),
        image_generator.check_health(),
    )

    overall = "healthy" if (db_ok and faiss_info["available"]) else "degraded"
    if not db_ok:
        overall = "unhealthy"

    return HealthResponse(
        status=overall,
        timestamp=datetime.now(timezone.utc),
        database=db_manager.status_detail(db_ok),
        redis=redis_info,
        faiss=faiss_info,
        llm=llm_info,
        image_service=image_info,
    )


@router.get("/dashboard", response_model=DashboardStatsResponse)
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsResponse:
    """Aggregate real database statistics for the primary SaaS dashboard."""
    total_customers = db.query(func.count(Customer.id)).scalar() or 0
    total_campaigns = db.query(func.count(Campaign.id)).scalar() or 0
    total_brand_documents = db.query(func.count(BrandDocument.id)).scalar() or 0

    successful_generations = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "completed")
        .scalar()
        or 0
    )
    partial_generations = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "partial_success")
        .scalar()
        or 0
    )
    failed_generations = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "failed")
        .scalar()
        or 0
    )

    avg_time = (
        db.query(func.avg(GenerationRequest.total_latency_ms))
        .filter(GenerationRequest.total_latency_ms.isnot(None))
        .scalar()
    )
    avg_generation_time_ms = round(float(avg_time), 2) if avg_time is not None else 0.0

    text_generation_count = (
        db.query(func.count(GeneratedAsset.id))
        .filter(GeneratedAsset.asset_type == "text", GeneratedAsset.status == "completed")
        .scalar()
        or 0
    )
    image_generation_count = (
        db.query(func.count(GeneratedAsset.id))
        .filter(GeneratedAsset.asset_type == "image", GeneratedAsset.status == "completed")
        .scalar()
        or 0
    )

    recent = db.query(Campaign).order_by(Campaign.created_at.desc()).limit(6).all()
    recent_campaigns: List[Dict[str, Any]] = [
        {
            "campaign_id": c.campaign_id,
            "customer_name": c.customer_name_snapshot,
            "product_name": c.product_name,
            "brand_name": c.brand_name,
            "modality": c.modality,
            "status": c.status,
            "headline": c.headline,
            "total_latency_ms": c.total_latency_ms,
            "created_at": c.created_at.isoformat(),
        }
        for c in recent
    ]

    # Daily analytics over last 7 days
    now = datetime.now(timezone.utc)
    start_day = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    recent_reqs = (
        db.query(GenerationRequest)
        .filter(GenerationRequest.created_at >= start_day)
        .all()
    )

    buckets: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "completed": 0, "partial_success": 0, "failed": 0}
    )
    for offset in range(7):
        day_key = (start_day + timedelta(days=offset)).strftime("%Y-%m-%d")
        _ = buckets[day_key]

    for req in recent_reqs:
        day_key = req.created_at.strftime("%Y-%m-%d")
        buckets[day_key]["total"] += 1
        if req.status == "completed":
            buckets[day_key]["completed"] += 1
        elif req.status == "partial_success":
            buckets[day_key]["partial_success"] += 1
        elif req.status == "failed":
            buckets[day_key]["failed"] += 1

    daily_analytics = [
        DailyCampaignMetric(date=day, **counts)
        for day, counts in sorted(buckets.items(), key=lambda x: x[0])
    ]

    return DashboardStatsResponse(
        total_customers=total_customers,
        total_campaigns=total_campaigns,
        successful_generations=successful_generations,
        partial_generations=partial_generations,
        failed_generations=failed_generations,
        average_generation_time_ms=avg_generation_time_ms,
        text_generation_count=text_generation_count,
        image_generation_count=image_generation_count,
        total_brand_documents=total_brand_documents,
        recent_campaigns=recent_campaigns,
        daily_analytics=daily_analytics,
    )


@router.get("/metrics", response_model=MonitoringOverviewResponse)
async def get_monitoring_metrics(db: Session = Depends(get_db)) -> MonitoringOverviewResponse:
    """Return real backend execution telemetry, latencies, queue depth, and errors."""
    total_requests = db.query(func.count(GenerationRequest.id)).scalar() or 0
    successful = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "completed")
        .scalar()
        or 0
    )
    partial = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "partial_success")
        .scalar()
        or 0
    )
    failed = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status == "failed")
        .scalar()
        or 0
    )
    active_jobs = (
        db.query(func.count(GenerationRequest.id))
        .filter(GenerationRequest.status.in_(["pending", "processing"]))
        .scalar()
        or 0
    )

    avg_api = db.query(func.avg(GenerationRequest.api_latency_ms)).scalar()
    avg_text = db.query(func.avg(GenerationRequest.text_latency_ms)).scalar()
    avg_image = db.query(func.avg(GenerationRequest.image_latency_ms)).scalar()

    errors = (
        db.query(SystemLog)
        .filter(SystemLog.status.in_(["failed", "partial_success"]))
        .order_by(SystemLog.request_timestamp.desc())
        .limit(15)
        .all()
    )

    llm_health, image_health = await asyncio.gather(
        text_generator.check_health(),
        image_generator.check_health(),
    )

    return MonitoringOverviewResponse(
        total_api_requests=total_requests,
        successful_requests=successful,
        failed_requests=failed,
        partial_requests=partial,
        average_api_latency_ms=round(float(avg_api), 2) if avg_api is not None else 0.0,
        average_text_latency_ms=round(float(avg_text), 2) if avg_text is not None else 0.0,
        average_image_latency_ms=round(float(avg_image), 2) if avg_image is not None else 0.0,
        active_jobs=active_jobs,
        queue_status={
            "redis": redis_manager.status_detail,
            "celery_queue_depth": redis_manager.queue_depth(),
            "in_process_async_queue_depth": async_image_queue.depth,
        },
        model_availability={
            "llm": llm_health,
            "image_service": image_health,
            "faiss": brand_retriever.status_detail,
        },
        recent_errors=[
            SystemErrorEntry(
                id=e.id,
                request_id=e.request_id,
                customer_id=e.customer_id,
                generation_type=e.generation_type,
                selected_model=e.selected_model,
                event=e.event,
                status=e.status,
                error_details=e.error_details,
                request_timestamp=e.request_timestamp,
            )
            for e in errors
        ],
    )
