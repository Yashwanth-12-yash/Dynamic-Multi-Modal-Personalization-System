"""Normalized SQLAlchemy ORM tables for the personalization platform."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Customer(Base):
    """Customer master profile."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    age_group: Mapped[str] = mapped_column(String(32), nullable=False, default="25-34")
    interests: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_categories: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    budget_preference: Mapped[str] = mapped_column(String(32), nullable=False, default="mid-range", index=True)
    preferred_channel: Mapped[str] = mapped_column(String(64), nullable=False, default="email")
    behavior_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    behaviors: Mapped[List["CustomerBehavior"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", lazy="selectin"
    )
    campaigns: Mapped[List["Campaign"]] = relationship(back_populates="customer")


class CustomerBehavior(Base):
    """Customer browsing, purchasing, and engagement signals."""

    __tablename__ = "customer_behavior"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_pk: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    browsing_history: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    purchase_history: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    engagement_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    behavior_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    customer: Mapped["Customer"] = relationship(back_populates="behaviors")


class BrandDocument(Base):
    """Uploaded brand knowledge documents indexed in FAISS."""

    __tablename__ = "brand_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    document_category: Mapped[str] = mapped_column(String(64), nullable=False, default="brand_guidelines")
    ingestion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Campaign(Base):
    """Generated personalized marketing campaigns."""

    __tablename__ = "campaigns"
    __table_args__ = (
        Index("ix_campaigns_status_created", "status", "created_at"),
        Index("ix_campaigns_brand_type", "brand_name", "campaign_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    customer_pk: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_id_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Default Brand", index=True)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    product_description: Mapped[str] = mapped_column(Text, nullable=False)
    campaign_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_audience: Mapped[str] = mapped_column(String(120), nullable=False)
    campaign_objective: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_tone: Mapped[str] = mapped_column(String(64), nullable=False)
    content_language: Mapped[str] = mapped_column(String(32), nullable=False, default="English")
    modality: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)

    headline: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    call_to_action: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    hashtags: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    reasoning_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_saved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    customer: Mapped[Optional["Customer"]] = relationship(back_populates="campaigns")
    requests: Mapped[List["GenerationRequest"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )
    assets: Mapped[List["GeneratedAsset"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class GenerationRequest(Base):
    """Per-request execution telemetry and modality status tracking."""

    __tablename__ = "generation_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    campaign_pk: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_pk: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    modality: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    text_status: Mapped[str] = mapped_column(String(32), nullable=False, default="skipped")
    image_status: Mapped[str] = mapped_column(String(32), nullable=False, default="skipped")
    text_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    image_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    api_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    text_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rag_chunks_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    text_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    campaign: Mapped["Campaign"] = relationship(back_populates="requests")
    assets: Mapped[List["GeneratedAsset"]] = relationship(
        back_populates="generation_request", cascade="all, delete-orphan"
    )


class GeneratedAsset(Base):
    """Generated text payloads and image artifacts linked to campaigns."""

    __tablename__ = "generated_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    campaign_pk: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_pk: Mapped[int] = mapped_column(
        Integer, ForeignKey("generation_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_used: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    public_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    campaign: Mapped["Campaign"] = relationship(back_populates="assets")
    generation_request: Mapped["GenerationRequest"] = relationship(back_populates="assets")


class SystemLog(Base):
    """Persisted structured audit and generation logs."""

    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    generation_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    selected_model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO", index=True)
    event: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    request_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completion_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
