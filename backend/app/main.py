"""FastAPI application entrypoint with lifespan initialization, middleware, and static assets."""

import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api import (
    routes_auth,
    routes_brand,
    routes_campaigns,
    routes_generate,
    routes_monitoring,
    routes_users,
)
from app.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, request_id_ctx, setup_logging
from app.core.rate_limit import limiter
from app.core.redis_client import redis_manager
from app.database.session import db_manager
from app.monitoring.metrics import HTTP_REQUESTS_TOTAL, export_prometheus_metrics
from app.rag.retriever import brand_retriever
from app.services.seed_data import ensure_seed_data
from app.workers.image_worker import async_image_queue

settings = get_settings()
setup_logging(level=settings.log_level, log_format=settings.log_format)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize DB, Redis, FAISS index, seed data, and async background worker pool."""
    _ = app
    logger.info("Starting %s (%s)", settings.app_name, settings.app_env)

    settings.upload_path.mkdir(parents=True, exist_ok=True)
    settings.faiss_path.mkdir(parents=True, exist_ok=True)
    settings.generated_assets_path.mkdir(parents=True, exist_ok=True)

    redis_manager.connect()
    db_manager.init_engine()
    db_ok = db_manager.verify_connection()
    if db_ok:
        db_manager.create_tables()
    else:
        logger.error("Database connection unavailable at startup: %s", db_manager.last_error)

    brand_retriever.initialize()

    if db_ok:
        try:
            with db_manager.session_scope() as session:
                seed_summary = ensure_seed_data(session, settings)
                logger.info("Startup seed check completed: %s", seed_summary)
        except Exception as exc:
            logger.warning("Startup seed skipped due to error: %s", exc)

    await async_image_queue.start()
    yield
    await async_image_queue.stop()
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Production-style AI Dynamic Multi-Modal Personalization System using "
            "FastAPI, MySQL 8, Redis, FAISS RAG, Llama 3.1 (Ollama/vLLM), and SDXL (ComfyUI)."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> Response:
        from fastapi.responses import JSONResponse

        _ = request
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded: {exc.detail}",
                    "request_id": request_id_ctx.get(),
                }
            },
        )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        req_id = request.headers.get("X-Request-ID") or f"REQ_{uuid.uuid4().hex[:12].upper()}"
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.2f}"
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=request.url.path,
                status_code=str(response.status_code),
            ).inc()
            return response
        finally:
            request_id_ctx.reset(token)

    # Mount generated assets directory
    settings.generated_assets_path.mkdir(parents=True, exist_ok=True)
    app.mount(
        settings.public_assets_base_url,
        StaticFiles(directory=str(settings.generated_assets_path)),
        name="generated_assets",
    )

    # Versioned API v1 routers
    prefix = settings.api_v1_prefix
    app.include_router(routes_auth.router, prefix=prefix)
    app.include_router(routes_users.router, prefix=prefix)
    app.include_router(routes_brand.router, prefix=prefix)
    app.include_router(routes_generate.router, prefix=prefix)
    app.include_router(routes_campaigns.router, prefix=prefix)
    app.include_router(routes_monitoring.router, prefix=prefix)

    @app.get("/metrics", tags=["Monitoring & Health"])
    def prometheus_metrics() -> Response:
        """Expose Prometheus-formatted metrics."""
        payload, content_type = export_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    @app.get("/", tags=["Root"])
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    return app


app = create_app()
