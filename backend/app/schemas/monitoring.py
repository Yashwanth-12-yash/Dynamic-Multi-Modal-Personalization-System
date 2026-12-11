"""Monitoring, dashboard analytics, and health check schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class DailyCampaignMetric(BaseModel):
    date: str
    total: int
    completed: int
    partial_success: int
    failed: int


class DashboardStatsResponse(BaseModel):
    total_customers: int
    total_campaigns: int
    successful_generations: int
    partial_generations: int
    failed_generations: int
    average_generation_time_ms: float
    text_generation_count: int
    image_generation_count: int
    total_brand_documents: int
    recent_campaigns: List[Dict[str, Any]]
    daily_analytics: List[DailyCampaignMetric]


class SystemErrorEntry(BaseModel):
    id: int
    request_id: str
    customer_id: Optional[str]
    generation_type: Optional[str]
    selected_model: Optional[str]
    event: str
    status: str
    error_details: Optional[str]
    request_timestamp: datetime


class MonitoringOverviewResponse(BaseModel):
    total_api_requests: int
    successful_requests: int
    failed_requests: int
    partial_requests: int
    average_api_latency_ms: float
    average_text_latency_ms: float
    average_image_latency_ms: float
    active_jobs: int
    queue_status: Dict[str, Any]
    model_availability: Dict[str, Any]
    recent_errors: List[SystemErrorEntry]


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    database: Dict[str, Any]
    redis: Dict[str, Any]
    faiss: Dict[str, Any]
    llm: Dict[str, Any]
    image_service: Dict[str, Any]
