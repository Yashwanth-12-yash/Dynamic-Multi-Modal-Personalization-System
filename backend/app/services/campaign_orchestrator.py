"""Multi-modal campaign orchestration coordinating RAG, text, image, caching, deduplication, and persistence."""

import asyncio
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.redis_client import redis_manager
from app.monitoring.metrics import (
    ACTIVE_JOBS_GAUGE,
    GENERATION_LATENCY_SECONDS,
    GENERATION_REQUESTS_TOTAL,
    RAG_RETRIEVALS_TOTAL,
    record_system_log,
)
from app.rag.retriever import brand_retriever
from app.schemas.brand import BrandChunkHit
from app.schemas.generation import (
    CampaignGenerateRequest,
    GenerationModality,
    GenerationResponse,
    ImageModalityResult,
    StructuredMarketingText,
    TextModalityResult,
)
from app.services.image_generator import image_generator
from app.services.personalization import personalization_engine
from app.services.text_generator import text_generator

logger = get_logger(__name__)


class CampaignOrchestrator:
    """Coordinates personalization, non-blocking RAG retrieval, text LLM, SDXL image generation, and storage."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._text_semaphore = asyncio.Semaphore(self.settings.max_concurrent_text_jobs)
        self._image_semaphore = asyncio.Semaphore(self.settings.max_concurrent_image_jobs)
        self._inflight_locks: Dict[str, asyncio.Lock] = {}
        self._local_idempotency_cache: Dict[str, tuple[float, Dict[str, Any]]] = {}

    @staticmethod
    def _cache_key(request: CampaignGenerateRequest, modality: str) -> str:
        fingerprint = json.dumps(
            {
                "customer_id": request.customer_id,
                "brand_name": request.brand_name,
                "product_name": request.product_name,
                "product_description": request.product_description,
                "campaign_type": request.campaign_type,
                "target_audience": request.target_audience,
                "campaign_objective": request.campaign_objective,
                "preferred_tone": request.preferred_tone,
                "content_language": request.content_language,
                "modality": modality,
            },
            sort_keys=True,
        )
        return f"dmps:gen_text:{hashlib.sha256(fingerprint.encode('utf-8')).hexdigest()}"

    def _get_idempotency_lock(self, key: str) -> asyncio.Lock:
        lock = self._inflight_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._inflight_locks[key] = lock
        return lock

    def _get_idempotent_response(self, idempotency_key: str) -> Optional[GenerationResponse]:
        redis_key = f"dmps:idem:{idempotency_key}"
        cached = redis_manager.get_json(redis_key)
        if isinstance(cached, dict) and "request_id" in cached:
            return GenerationResponse.model_validate(cached)

        entry = self._local_idempotency_cache.get(idempotency_key)
        if entry is not None:
            expires_at, payload = entry
            if time.monotonic() < expires_at:
                return GenerationResponse.model_validate(payload)
            self._local_idempotency_cache.pop(idempotency_key, None)
        return None

    def _save_idempotent_response(self, idempotency_key: str, response: GenerationResponse) -> None:
        dumped = response.model_dump(mode="json")
        redis_manager.set_json(f"dmps:idem:{idempotency_key}", dumped, ttl_seconds=600)
        if len(self._local_idempotency_cache) > 500:
            self._local_idempotency_cache.clear()
        self._local_idempotency_cache[idempotency_key] = (time.monotonic() + 600.0, dumped)

    async def _retrieve_brand_context_async(
        self,
        *,
        brand_name: str,
        rag_query: str,
    ) -> List[BrandChunkHit]:
        """Run CPU embedding & FAISS search in a worker thread so FastAPI event loop stays unblocked."""
        try:
            hits = await asyncio.to_thread(
                brand_retriever.search,
                query=rag_query,
                brand_name=brand_name,
            )
            RAG_RETRIEVALS_TOTAL.labels(status="hit" if hits else "empty").inc()
            return hits
        except Exception as exc:
            RAG_RETRIEVALS_TOTAL.labels(status="error").inc()
            logger.warning("RAG retrieval error: %s", exc)
            return []

    async def execute_generation(
        self,
        db: Session,
        request: CampaignGenerateRequest,
        modality: GenerationModality,
        *,
        bypass_cache: bool = False,
        idempotency_key: Optional[str] = None,
        background_task_dispatcher: Optional[Any] = None,
    ) -> GenerationResponse:
        """Run text, image, or multimodal generation with deduplication and partial-failure resilience."""
        if idempotency_key:
            lock = self._get_idempotency_lock(idempotency_key)
            async with lock:
                existing = self._get_idempotent_response(idempotency_key)
                if existing is not None:
                    existing.cache_hit = True
                    return existing
                result = await self._execute_generation_impl(
                    db=db,
                    request=request,
                    modality=modality,
                    bypass_cache=bypass_cache,
                    background_task_dispatcher=background_task_dispatcher,
                )
                self._save_idempotent_response(idempotency_key, result)
                return result

        return await self._execute_generation_impl(
            db=db,
            request=request,
            modality=modality,
            bypass_cache=bypass_cache,
            background_task_dispatcher=background_task_dispatcher,
        )

    async def _execute_generation_impl(
        self,
        *,
        db: Session,
        request: CampaignGenerateRequest,
        modality: GenerationModality,
        bypass_cache: bool,
        background_task_dispatcher: Optional[Any],
    ) -> GenerationResponse:
        from app.models.entities import Campaign, GeneratedAsset, GenerationRequest

        req_start = time.perf_counter()
        request_timestamp = datetime.now(timezone.utc)
        request_id = f"GEN_{uuid.uuid4().hex[:10].upper()}"

        customer_ctx = personalization_engine.build_context(db, request.customer_id)
        rag_query = personalization_engine.build_rag_query(
            customer_ctx,
            request.product_name,
            request.campaign_type,
            request.campaign_objective,
        )
        brand_hits = await self._retrieve_brand_context_async(
            brand_name=request.brand_name,
            rag_query=rag_query,
        )

        campaign: Optional[Campaign] = None
        if request.campaign_id:
            campaign = db.query(Campaign).filter(Campaign.campaign_id == request.campaign_id).first()
            if not campaign:
                raise NotFoundError(f"Campaign '{request.campaign_id}' was not found.")
        if campaign is None:
            campaign = Campaign(
                campaign_id=f"CMP_{uuid.uuid4().hex[:10].upper()}",
                customer_pk=customer_ctx.customer_pk,
                customer_id_ref=customer_ctx.customer_id,
                customer_name_snapshot=customer_ctx.display_name,
                brand_name=request.brand_name,
                product_name=request.product_name,
                product_description=request.product_description,
                campaign_type=request.campaign_type,
                target_audience=request.target_audience,
                campaign_objective=request.campaign_objective,
                preferred_tone=request.preferred_tone,
                content_language=request.content_language,
                modality=modality,
                status="processing",
                is_saved=request.save_campaign,
            )
            db.add(campaign)
            db.flush()
        else:
            campaign.modality = modality
            campaign.status = "processing"

        gen_req = GenerationRequest(
            request_id=request_id,
            campaign_pk=campaign.id,
            customer_pk=customer_ctx.customer_pk,
            modality=modality,
            status="processing",
            text_status="pending" if modality in ("text", "multimodal") else "skipped",
            image_status="pending" if modality in ("image", "multimodal") else "skipped",
            rag_chunks_used=len(brand_hits),
        )
        db.add(gen_req)
        db.commit()
        db.refresh(campaign)
        db.refresh(gen_req)

        text_result_obj: Optional[StructuredMarketingText] = None
        text_modality_res: Optional[TextModalityResult] = None
        image_modality_res: Optional[ImageModalityResult] = None
        cache_hit = False

        if modality == "image" and campaign.headline and campaign.description:
            text_result_obj = StructuredMarketingText(
                headline=campaign.headline,
                description=campaign.description,
                call_to_action=campaign.call_to_action or "Learn More",
                hashtags=campaign.hashtags or [],
                reasoning_summary=campaign.reasoning_summary or "Existing campaign text context.",
            )

        # 1. Text generation stage
        if modality in ("text", "multimodal"):
            cache_key = self._cache_key(request, "text")
            cached_text = None if bypass_cache else redis_manager.get_json(cache_key)
            if isinstance(cached_text, dict) and "payload" in cached_text:
                cache_hit = True
                parsed_cached = StructuredMarketingText.model_validate(cached_text["payload"])
                text_result_obj = parsed_cached
                gen_req.text_status = "completed"
                gen_req.text_model = cached_text.get("model_used", self.settings.llm_primary_model)
                cached_provider = cached_text.get("provider", self.settings.llm_provider)
                gen_req.text_latency_ms = 0.0
                gen_req.cache_hit = True
                campaign.headline = parsed_cached.headline
                campaign.description = parsed_cached.description
                campaign.call_to_action = parsed_cached.call_to_action
                campaign.hashtags = parsed_cached.hashtags
                campaign.reasoning_summary = parsed_cached.reasoning_summary
                text_modality_res = TextModalityResult(
                    status="completed",
                    headline=parsed_cached.headline,
                    description=parsed_cached.description,
                    call_to_action=parsed_cached.call_to_action,
                    hashtags=parsed_cached.hashtags,
                    reasoning_summary=parsed_cached.reasoning_summary,
                    model_provider=cached_provider,
                    model_used=gen_req.text_model,
                    latency_ms=0.0,
                )
            else:
                ACTIVE_JOBS_GAUGE.labels(modality="text").inc()
                try:
                    async with self._text_semaphore:
                        text_out = await text_generator.generate(
                            customer=customer_ctx,
                            brand_name=request.brand_name,
                            product_name=request.product_name,
                            product_description=request.product_description,
                            campaign_type=request.campaign_type,
                            target_audience=request.target_audience,
                            campaign_objective=request.campaign_objective,
                            preferred_tone=request.preferred_tone,
                            content_language=request.content_language,
                            brand_hits=brand_hits,
                        )
                    text_result_obj = text_out.payload
                    gen_req.text_status = "completed"
                    gen_req.text_model = f"{text_out.provider}/{text_out.model_used}"
                    gen_req.text_latency_ms = text_out.latency_ms
                    campaign.headline = text_out.payload.headline
                    campaign.description = text_out.payload.description
                    campaign.call_to_action = text_out.payload.call_to_action
                    campaign.hashtags = text_out.payload.hashtags
                    campaign.reasoning_summary = text_out.payload.reasoning_summary

                    db.add(
                        GeneratedAsset(
                            asset_id=f"AST_{uuid.uuid4().hex[:12].upper()}",
                            campaign_pk=campaign.id,
                            request_pk=gen_req.id,
                            asset_type="text",
                            model_used=f"{text_out.provider}/{text_out.model_used}",
                            prompt_used=text_out.prompt_used,
                            content_json=text_out.payload.model_dump(),
                            latency_ms=text_out.latency_ms,
                            status="completed",
                        )
                    )
                    GENERATION_LATENCY_SECONDS.labels(modality=modality, stage="text").observe(
                        text_out.latency_ms / 1000.0
                    )
                    redis_manager.set_json(
                        cache_key,
                        {
                            "payload": text_out.payload.model_dump(),
                            "model_used": text_out.model_used,
                            "provider": text_out.provider,
                        },
                    )
                    text_modality_res = TextModalityResult(
                        status="completed",
                        headline=text_out.payload.headline,
                        description=text_out.payload.description,
                        call_to_action=text_out.payload.call_to_action,
                        hashtags=text_out.payload.hashtags,
                        reasoning_summary=text_out.payload.reasoning_summary,
                        model_provider=text_out.provider,
                        model_used=text_out.model_used,
                        token_usage=text_out.token_usage,
                        latency_ms=text_out.latency_ms,
                    )
                except Exception as exc:
                    gen_req.text_status = "failed"
                    gen_req.text_error = str(exc)
                    text_modality_res = TextModalityResult(status="failed", error=str(exc))
                finally:
                    ACTIVE_JOBS_GAUGE.labels(modality="text").dec()

        # 2. Image generation stage (async worker or bounded sync)
        if modality in ("image", "multimodal"):
            if request.async_image and background_task_dispatcher is not None:
                job_id = f"IMGJOB_{uuid.uuid4().hex[:10].upper()}"
                gen_req.image_status = "queued"
                redis_manager.set_job_status(
                    request_id,
                    {
                        "request_id": request_id,
                        "campaign_id": campaign.campaign_id,
                        "status": "processing",
                        "image_status": "queued",
                        "job_id": job_id,
                    },
                )
                background_task_dispatcher(
                    request_id=request_id,
                    campaign_id=campaign.campaign_id,
                    customer_id=customer_ctx.customer_id,
                    brand_name=request.brand_name,
                    product_name=request.product_name,
                    product_description=request.product_description,
                    campaign_type=request.campaign_type,
                    campaign_objective=request.campaign_objective,
                    preferred_tone=request.preferred_tone,
                    text_payload=text_result_obj.model_dump() if text_result_obj else None,
                )
                image_modality_res = ImageModalityResult(
                    status="queued",
                    job_id=job_id,
                    image_url=None,
                    model_provider=self.settings.image_provider,
                )
            else:
                ACTIVE_JOBS_GAUGE.labels(modality="image").inc()
                try:
                    async with self._image_semaphore:
                        img_out = await image_generator.generate(
                            customer=customer_ctx,
                            brand_name=request.brand_name,
                            product_name=request.product_name,
                            product_description=request.product_description,
                            campaign_type=request.campaign_type,
                            campaign_objective=request.campaign_objective,
                            preferred_tone=request.preferred_tone,
                            brand_hits=brand_hits,
                            text_result=text_result_obj,
                        )
                    gen_req.image_status = "completed"
                    gen_req.image_model = f"{img_out.provider}/{img_out.model_used}"
                    gen_req.image_latency_ms = img_out.latency_ms
                    campaign.image_url = img_out.public_url

                    db.add(
                        GeneratedAsset(
                            asset_id=img_out.asset_id,
                            campaign_pk=campaign.id,
                            request_pk=gen_req.id,
                            asset_type="image",
                            model_used=f"{img_out.provider}/{img_out.model_used}",
                            prompt_used=img_out.prompt_used,
                            file_path=img_out.file_path,
                            public_url=img_out.public_url,
                            width=img_out.width,
                            height=img_out.height,
                            latency_ms=img_out.latency_ms,
                            status="completed",
                        )
                    )
                    GENERATION_LATENCY_SECONDS.labels(modality=modality, stage="image").observe(
                        img_out.latency_ms / 1000.0
                    )
                    image_modality_res = ImageModalityResult(
                        status="completed",
                        image_url=img_out.public_url,
                        prompt_used=img_out.prompt_used,
                        model_provider=img_out.provider,
                        model_used=img_out.model_used,
                        width=img_out.width,
                        height=img_out.height,
                        latency_ms=img_out.latency_ms,
                        job_id=img_out.job_id,
                    )
                except Exception as exc:
                    gen_req.image_status = "failed"
                    gen_req.image_error = str(exc)
                    image_modality_res = ImageModalityResult(
                        status="failed",
                        image_url=None,
                        model_provider=self.settings.image_provider,
                        error=str(exc),
                    )
                finally:
                    ACTIVE_JOBS_GAUGE.labels(modality="image").dec()

        # 3. Compute overall status cleanly
        if modality == "text":
            overall_status = "completed" if gen_req.text_status == "completed" else "failed"
        elif modality == "image":
            if gen_req.image_status == "queued":
                overall_status = "processing"
            elif gen_req.image_status == "completed":
                overall_status = "completed"
            else:
                overall_status = "failed"
        else:
            if gen_req.image_status == "queued":
                overall_status = "processing" if gen_req.text_status == "completed" else "partial_success"
            elif gen_req.text_status == "completed" and gen_req.image_status == "completed":
                overall_status = "completed"
            elif gen_req.text_status == "completed" or gen_req.image_status == "completed":
                overall_status = "partial_success"
            else:
                overall_status = "failed"

        total_latency_ms = round((time.perf_counter() - req_start) * 1000, 2)
        gen_req.status = overall_status
        gen_req.api_latency_ms = total_latency_ms
        gen_req.total_latency_ms = total_latency_ms
        gen_req.error_message = "; ".join(
            msg for msg in (gen_req.text_error, gen_req.image_error) if msg
        ) or None
        if overall_status != "processing":
            gen_req.completed_at = datetime.now(timezone.utc)

        campaign.status = overall_status
        campaign.total_latency_ms = total_latency_ms
        db.commit()
        db.refresh(gen_req)

        GENERATION_REQUESTS_TOTAL.labels(modality=modality, status=overall_status).inc()
        GENERATION_LATENCY_SECONDS.labels(modality=modality, stage="total").observe(total_latency_ms / 1000.0)

        record_system_log(
            db,
            request_id=request_id,
            customer_id=customer_ctx.customer_id,
            generation_type=modality,
            selected_model=gen_req.text_model or gen_req.image_model,
            level="ERROR" if overall_status == "failed" else ("WARNING" if overall_status == "partial_success" else "INFO"),
            event="campaign_generation",
            status=overall_status,
            duration_ms=total_latency_ms,
            error_details=gen_req.error_message,
            metadata={
                "campaign_id": campaign.campaign_id,
                "rag_chunks_used": len(brand_hits),
                "cache_hit": cache_hit,
                "text_latency_ms": gen_req.text_latency_ms,
                "image_latency_ms": gen_req.image_latency_ms,
            },
            request_timestamp=request_timestamp,
            completion_timestamp=datetime.now(timezone.utc),
        )

        redis_manager.set_job_status(
            request_id,
            {
                "request_id": request_id,
                "campaign_id": campaign.campaign_id,
                "status": overall_status,
                "text_status": gen_req.text_status,
                "image_status": gen_req.image_status,
                "image_url": campaign.image_url,
            },
        )

        return GenerationResponse(
            request_id=request_id,
            campaign_id=campaign.campaign_id,
            customer_id=customer_ctx.customer_id,
            modality=modality,
            status=overall_status,
            text=text_modality_res,
            image=image_modality_res,
            brand_context_used=[f"{hit.title} ({hit.document_category})" for hit in brand_hits],
            rag_chunks_used=len(brand_hits),
            cache_hit=cache_hit,
            api_latency_ms=total_latency_ms,
            text_latency_ms=gen_req.text_latency_ms,
            image_latency_ms=gen_req.image_latency_ms,
            total_latency_ms=total_latency_ms,
            created_at=gen_req.created_at,
        )


campaign_orchestrator = CampaignOrchestrator()
