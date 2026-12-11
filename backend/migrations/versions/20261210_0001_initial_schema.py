"""Initial normalized schema for Dynamic Multi-Modal Personalization System.

Revision ID: 20261210_0001
Revises:
Create Date: 2026-12-10 21:50:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261210_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("age_group", sa.String(length=32), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("preferred_categories", sa.JSON(), nullable=False),
        sa.Column("budget_preference", sa.String(length=32), nullable=False),
        sa.Column("preferred_channel", sa.String(length=64), nullable=False),
        sa.Column("behavior_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_id"),
    )
    op.create_index("ix_customers_customer_id", "customers", ["customer_id"], unique=True)
    op.create_index("ix_customers_budget_preference", "customers", ["budget_preference"])

    op.create_table(
        "customer_behavior",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("customer_pk", sa.Integer(), nullable=False),
        sa.Column("browsing_history", sa.JSON(), nullable=False),
        sa.Column("purchase_history", sa.JSON(), nullable=False),
        sa.Column("engagement_score", sa.Float(), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("behavior_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_pk"], ["customers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customer_behavior_customer_pk", "customer_behavior", ["customer_pk"])

    op.create_table(
        "brand_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("brand_name", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("document_category", sa.String(length=64), nullable=False),
        sa.Column("ingestion_status", sa.String(length=32), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id"),
    )
    op.create_index("ix_brand_documents_document_id", "brand_documents", ["document_id"], unique=True)
    op.create_index("ix_brand_documents_brand_name", "brand_documents", ["brand_name"])
    op.create_index("ix_brand_documents_ingestion_status", "brand_documents", ["ingestion_status"])

    op.create_table(
        "campaigns",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("campaign_id", sa.String(length=64), nullable=False),
        sa.Column("customer_pk", sa.Integer(), nullable=True),
        sa.Column("customer_id_ref", sa.String(length=64), nullable=False),
        sa.Column("customer_name_snapshot", sa.String(length=120), nullable=False),
        sa.Column("brand_name", sa.String(length=120), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("product_description", sa.Text(), nullable=False),
        sa.Column("campaign_type", sa.String(length=64), nullable=False),
        sa.Column("target_audience", sa.String(length=120), nullable=False),
        sa.Column("campaign_objective", sa.Text(), nullable=False),
        sa.Column("preferred_tone", sa.String(length=64), nullable=False),
        sa.Column("content_language", sa.String(length=32), nullable=False),
        sa.Column("modality", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("headline", sa.String(length=300), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("call_to_action", sa.String(length=160), nullable=True),
        sa.Column("hashtags", sa.JSON(), nullable=True),
        sa.Column("reasoning_summary", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(length=512), nullable=True),
        sa.Column("is_saved", sa.Boolean(), nullable=False),
        sa.Column("total_latency_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_pk"], ["customers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("campaign_id"),
    )
    op.create_index("ix_campaigns_campaign_id", "campaigns", ["campaign_id"], unique=True)
    op.create_index("ix_campaigns_customer_pk", "campaigns", ["customer_pk"])
    op.create_index("ix_campaigns_customer_id_ref", "campaigns", ["customer_id_ref"])
    op.create_index("ix_campaigns_brand_name", "campaigns", ["brand_name"])
    op.create_index("ix_campaigns_product_name", "campaigns", ["product_name"])
    op.create_index("ix_campaigns_campaign_type", "campaigns", ["campaign_type"])
    op.create_index("ix_campaigns_modality", "campaigns", ["modality"])
    op.create_index("ix_campaigns_status", "campaigns", ["status"])
    op.create_index("ix_campaigns_status_created", "campaigns", ["status", "created_at"])
    op.create_index("ix_campaigns_brand_type", "campaigns", ["brand_name", "campaign_type"])

    op.create_table(
        "generation_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_pk", sa.Integer(), nullable=False),
        sa.Column("customer_pk", sa.Integer(), nullable=True),
        sa.Column("modality", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("text_status", sa.String(length=32), nullable=False),
        sa.Column("image_status", sa.String(length=32), nullable=False),
        sa.Column("text_model", sa.String(length=120), nullable=True),
        sa.Column("image_model", sa.String(length=120), nullable=True),
        sa.Column("api_latency_ms", sa.Float(), nullable=True),
        sa.Column("text_latency_ms", sa.Float(), nullable=True),
        sa.Column("image_latency_ms", sa.Float(), nullable=True),
        sa.Column("total_latency_ms", sa.Float(), nullable=True),
        sa.Column("cache_hit", sa.Boolean(), nullable=False),
        sa.Column("rag_chunks_used", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("text_error", sa.Text(), nullable=True),
        sa.Column("image_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["campaign_pk"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_pk"], ["customers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id"),
    )
    op.create_index("ix_generation_requests_request_id", "generation_requests", ["request_id"], unique=True)
    op.create_index("ix_generation_requests_campaign_pk", "generation_requests", ["campaign_pk"])
    op.create_index("ix_generation_requests_status", "generation_requests", ["status"])

    op.create_table(
        "generated_assets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("asset_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_pk", sa.Integer(), nullable=False),
        sa.Column("request_pk", sa.Integer(), nullable=False),
        sa.Column("asset_type", sa.String(length=32), nullable=False),
        sa.Column("model_used", sa.String(length=120), nullable=False),
        sa.Column("prompt_used", sa.Text(), nullable=True),
        sa.Column("content_json", sa.JSON(), nullable=True),
        sa.Column("file_path", sa.String(length=512), nullable=True),
        sa.Column("public_url", sa.String(length=512), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campaign_pk"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["request_pk"], ["generation_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
    )
    op.create_index("ix_generated_assets_asset_id", "generated_assets", ["asset_id"], unique=True)
    op.create_index("ix_generated_assets_campaign_pk", "generated_assets", ["campaign_pk"])
    op.create_index("ix_generated_assets_request_pk", "generated_assets", ["request_pk"])
    op.create_index("ix_generated_assets_asset_type", "generated_assets", ["asset_type"])

    op.create_table(
        "system_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=True),
        sa.Column("generation_type", sa.String(length=32), nullable=True),
        sa.Column("selected_model", sa.String(length=120), nullable=True),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("event", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("error_details", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("request_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completion_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_system_logs_request_id", "system_logs", ["request_id"])
    op.create_index("ix_system_logs_customer_id", "system_logs", ["customer_id"])
    op.create_index("ix_system_logs_level", "system_logs", ["level"])
    op.create_index("ix_system_logs_event", "system_logs", ["event"])
    op.create_index("ix_system_logs_status", "system_logs", ["status"])


def downgrade() -> None:
    op.drop_table("system_logs")
    op.drop_table("generated_assets")
    op.drop_table("generation_requests")
    op.drop_table("campaigns")
    op.drop_table("brand_documents")
    op.drop_table("customer_behavior")
    op.drop_table("customers")
