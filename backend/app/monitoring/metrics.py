"""Prometheus metrics and structured audit logging helpers."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy.orm import Session

from app.core.logging import get_logger, redact_sensitive_fields
from app.models.entities import SystemLog

logger = get_logger(__name__)

HTTP_REQUESTS_TOTAL = Counter(
    "dmps_http_requests_total",
    "Total HTTP API requests",
    ["method", "path", "status_code"],
)

GENERATION_REQUESTS_TOTAL = Counter(
    "dmps_generation_requests_total",
    "Total campaign generation requests by modality and outcome",
    ["modality", "status"],
)

GENERATION_LATENCY_SECONDS = Histogram(
    "dmps_generation_latency_seconds",
    "Generation latency in seconds by modality and stage",
    ["modality", "stage"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 20.0, 45.0, 90.0),
)

ACTIVE_JOBS_GAUGE = Gauge(
    "dmps_active_jobs",
    "Number of currently active generation jobs",
    ["modality"],
)

MODEL_AVAILABILITY_GAUGE = Gauge(
    "dmps_model_availability",
    "Availability status of AI services (1=available, 0=unavailable)",
    ["service", "model"],
)

RAG_RETRIEVALS_TOTAL = Counter(
    "dmps_rag_retrievals_total",
    "Total RAG retrieval operations by outcome",
    ["status"],
)


def export_prometheus_metrics() -> tuple[bytes, str]:
    """Return latest Prometheus text payload and content type."""
    return generate_latest(), CONTENT_TYPE_LATEST


def record_system_log(
    db: Session,
    *,
    request_id: str,
    event: str,
    status: str,
    level: str = "INFO",
    customer_id: Optional[str] = None,
    generation_type: Optional[str] = None,
    selected_model: Optional[str] = None,
    duration_ms: Optional[float] = None,
    error_details: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    request_timestamp: Optional[datetime] = None,
    completion_timestamp: Optional[datetime] = None,
) -> None:
    """Persist a structured event log row without failing the main request path."""
    try:
        now = datetime.now(timezone.utc)
        entry = SystemLog(
            request_id=request_id,
            customer_id=customer_id,
            generation_type=generation_type,
            selected_model=selected_model,
            level=level,
            event=event,
            status=status,
            duration_ms=duration_ms,
            error_details=error_details,
            metadata_json=redact_sensitive_fields(metadata or {}),
            request_timestamp=request_timestamp or now,
            completion_timestamp=completion_timestamp or now,
        )
        db.add(entry)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Unable to persist system_log entry (%s): %s", event, exc)
