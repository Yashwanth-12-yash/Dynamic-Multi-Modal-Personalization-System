"""Background image generation worker (Celery task + bounded asyncio queue fallback)."""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.config import get_settings
from app.core.logging import get_logger
from app.core.redis_client import redis_manager
from app.database.session import db_manager
from app.models.entities import Campaign, GeneratedAsset, GenerationRequest
from app.monitoring.metrics import (
    ACTIVE_JOBS_GAUGE,
    GENERATION_LATENCY_SECONDS,
    GENERATION_REQUESTS_TOTAL,
    record_system_log,
)
from app.rag.retriever import brand_retriever
from app.schemas.generation import StructuredMarketingText
from app.services.image_generator import image_generator
from app.services.personalization import personalization_engine
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


async def process_image_job_async(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Execute background SDXL image generation and persist result or failure."""
    request_id = payload["request_id"]
    campaign_id = payload["campaign_id"]
    customer_id = payload["customer_id"]
    brand_name = payload["brand_name"]

    ACTIVE_JOBS_GAUGE.labels(modality="image").inc()
    redis_manager.set_job_status(
        request_id,
        {
            "request_id": request_id,
            "campaign_id": campaign_id,
            "status": "processing",
            "image_status": "processing",
        },
    )

    with db_manager.session_scope() as db:
        campaign = db.query(Campaign).filter(Campaign.campaign_id == campaign_id).first()
        gen_req = db.query(GenerationRequest).filter(GenerationRequest.request_id == request_id).first()
        if not campaign or not gen_req:
            ACTIVE_JOBS_GAUGE.labels(modality="image").dec()
            return {"request_id": request_id, "status": "not_found"}

        try:
            customer_ctx = personalization_engine.build_context(db, customer_id)
            rag_query = personalization_engine.build_rag_query(
                customer_ctx,
                payload["product_name"],
                payload["campaign_type"],
                payload["campaign_objective"],
            )
            brand_hits = brand_retriever.search(query=rag_query, brand_name=brand_name)
            text_payload = payload.get("text_payload")
            text_obj = StructuredMarketingText.model_validate(text_payload) if text_payload else None

            img_out = await image_generator.generate(
                customer=customer_ctx,
                brand_name=brand_name,
                product_name=payload["product_name"],
                product_description=payload["product_description"],
                campaign_type=payload["campaign_type"],
                campaign_objective=payload["campaign_objective"],
                preferred_tone=payload["preferred_tone"],
                brand_hits=brand_hits,
                text_result=text_obj,
            )

            gen_req.image_status = "completed"
            gen_req.image_model = f"{img_out.provider}/{img_out.model_used}"
            gen_req.image_latency_ms = img_out.latency_ms
            gen_req.image_error = None
            gen_req.completed_at = datetime.now(timezone.utc)
            if gen_req.modality == "image":
                gen_req.status = "completed"
            elif gen_req.text_status == "completed":
                gen_req.status = "completed"
            else:
                gen_req.status = "partial_success"

            campaign.image_url = img_out.public_url
            campaign.status = gen_req.status

            db.add(
                GeneratedAsset(
                    asset_id=img_out.asset_id,
                    campaign_pk=campaign.id,
                    request_pk=gen_req.id,
                    asset_type="image",
                    model_used=img_out.model_used,
                    prompt_used=img_out.prompt_used,
                    file_path=img_out.file_path,
                    public_url=img_out.public_url,
                    width=img_out.width,
                    height=img_out.height,
                    latency_ms=img_out.latency_ms,
                    status="completed",
                )
            )
            GENERATION_LATENCY_SECONDS.labels(modality=gen_req.modality, stage="image").observe(
                img_out.latency_ms / 1000.0
            )
            GENERATION_REQUESTS_TOTAL.labels(modality="image_worker", status="completed").inc()

            record_system_log(
                db,
                request_id=request_id,
                customer_id=customer_id,
                generation_type="image",
                selected_model=img_out.model_used,
                level="INFO",
                event="background_image_generation",
                status="completed",
                duration_ms=img_out.latency_ms,
                metadata={"campaign_id": campaign_id, "asset_id": img_out.asset_id},
            )
            redis_manager.set_job_status(
                request_id,
                {
                    "request_id": request_id,
                    "campaign_id": campaign_id,
                    "status": gen_req.status,
                    "text_status": gen_req.text_status,
                    "image_status": "completed",
                    "image_url": img_out.public_url,
                },
            )
            return {"request_id": request_id, "status": gen_req.status, "image_url": img_out.public_url}

        except Exception as exc:
            gen_req.image_status = "failed"
            gen_req.image_error = str(exc)
            gen_req.error_message = "; ".join(
                m for m in (gen_req.text_error, gen_req.image_error) if m
            )
            gen_req.completed_at = datetime.now(timezone.utc)
            if gen_req.modality == "multimodal" and gen_req.text_status == "completed":
                gen_req.status = "partial_success"
            else:
                gen_req.status = "failed"
            campaign.status = gen_req.status

            GENERATION_REQUESTS_TOTAL.labels(modality="image_worker", status="failed").inc()
            record_system_log(
                db,
                request_id=request_id,
                customer_id=customer_id,
                generation_type="image",
                selected_model=get_settings().image_model_checkpoint,
                level="ERROR",
                event="background_image_generation",
                status="failed",
                error_details=str(exc),
                metadata={"campaign_id": campaign_id},
            )
            redis_manager.set_job_status(
                request_id,
                {
                    "request_id": request_id,
                    "campaign_id": campaign_id,
                    "status": gen_req.status,
                    "text_status": gen_req.text_status,
                    "image_status": "failed",
                    "image_url": None,
                    "error": str(exc),
                },
            )
            return {"request_id": request_id, "status": gen_req.status, "error": str(exc)}
        finally:
            ACTIVE_JOBS_GAUGE.labels(modality="image").dec()


@celery_app.task(name="dmps.generate_campaign_image")
def generate_campaign_image_task(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Celery entrypoint executing async image generation inside worker process."""
    return asyncio.run(process_image_job_async(payload))


class BoundedAsyncImageQueue:
    """In-process bounded async worker pool when Celery worker is not running separately."""

    def __init__(self) -> None:
        settings = get_settings()
        self._queue: Optional[asyncio.Queue[Dict[str, Any]]] = None
        self._workers: list[asyncio.Task[None]] = []
        self._max_workers = settings.max_concurrent_image_jobs
        self._max_depth = settings.queue_max_depth

    async def start(self) -> None:
        if self._queue is None:
            self._queue = asyncio.Queue(maxsize=self._max_depth)
        if not self._workers:
            for idx in range(self._max_workers):
                self._workers.append(asyncio.create_task(self._worker_loop(idx)))

    async def stop(self) -> None:
        for task in self._workers:
            task.cancel()
        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()

    async def _worker_loop(self, worker_id: int) -> None:
        assert self._queue is not None
        while True:
            payload = await self._queue.get()
            try:
                await process_image_job_async(payload)
            except Exception as exc:
                logger.error("Async image worker %d error: %s", worker_id, exc)
            finally:
                self._queue.task_done()

    def enqueue(self, **payload: Any) -> bool:
        if self._queue is None:
            return False
        try:
            self._queue.put_nowait(payload)
            return True
        except asyncio.QueueFull:
            logger.warning("Bounded async image queue is full (max=%d)", self._max_depth)
            return False

    @property
    def depth(self) -> int:
        return self._queue.qsize() if self._queue is not None else 0


async_image_queue = BoundedAsyncImageQueue()


def dispatch_image_job(**payload: Any) -> str:
    """Route background image job to Celery if workers are online, else bounded async queue."""
    if redis_manager.is_available:
        try:
            insp = celery_app.control.inspect(timeout=0.4)
            active_workers = insp.ping() if insp else None
            if active_workers:
                res = generate_campaign_image_task.delay(payload)
                return f"celery:{res.id}"
        except Exception:
            pass

    if async_image_queue.enqueue(**payload):
        return f"asyncio:{uuid.uuid4().hex[:8]}"
    raise RuntimeError("Background image generation queue is full; please retry shortly.")
