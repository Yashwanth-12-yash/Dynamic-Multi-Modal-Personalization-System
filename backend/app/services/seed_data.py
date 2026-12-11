"""Idempotent sample data seeder: customers, behaviors, PDF/DOCX brand documents, and campaigns."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

from docx import Document as DocxDocument
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.api.routes_brand import ingest_brand_document
from app.config import BACKEND_DIR, Settings, get_settings
from app.core.logging import get_logger
from app.models.entities import (
    BrandDocument,
    Campaign,
    Customer,
    CustomerBehavior,
    GeneratedAsset,
    GenerationRequest,
)

logger = get_logger(__name__)

SAMPLE_PRODUCTS: List[Dict[str, str]] = [
    {
        "brand_name": "Aether Audio",
        "product_name": "Aether Studio Pro Wireless Headphones",
        "product_description": "Flagship hybrid active noise-canceling over-ear wireless headphones with 45-hour battery life, lossless LDAC audio, and aerospace aluminum earcups.",
        "tier": "premium",
    },
    {
        "brand_name": "Aether Audio",
        "product_name": "Aether Air Lite Wireless Headphones",
        "product_description": "Lightweight everyday wireless headphones with punchy dynamic bass, 32-hour battery, fast USB-C charging, and comfortable memory-foam cushions.",
        "tier": "affordable",
    },
    {
        "brand_name": "Aether Audio",
        "product_name": "Aether Pulse ANC Earbuds",
        "product_description": "Compact true-wireless earbuds featuring adaptive transparency mode, dual-beam microphones, and IPX5 sweat resistance.",
        "tier": "mid-range",
    },
    {
        "brand_name": "Veloce Wear",
        "product_name": "Veloce Pace Watch X",
        "product_description": "Dual-band GPS multisport smartwatch with sapphire lens, 14-day battery endurance, and real-time cadence analytics.",
        "tier": "premium",
    },
    {
        "brand_name": "Veloce Wear",
        "product_name": "Veloce Aero Training Jacket",
        "product_description": "Breathable wind-resistant running shell crafted from recycled ripstop fibers with 360-degree reflective safety trim.",
        "tier": "mid-range",
    },
]


def _write_pdf_document(dest: Path, title: str, paragraphs: List[str]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(dest), pagesize=letter)
    width, height = letter
    y = height - 64
    c.setFont("Helvetica-Bold", 15)
    c.drawString(54, y, title)
    y -= 30
    c.setFont("Helvetica", 10.5)

    for para in paragraphs:
        words = para.split()
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if len(candidate) > 88:
                if y < 60:
                    c.showPage()
                    c.setFont("Helvetica", 10.5)
                    y = height - 60
                c.drawString(54, y, line)
                y -= 15
                line = word
            else:
                line = candidate
        if line:
            if y < 60:
                c.showPage()
                c.setFont("Helvetica", 10.5)
                y = height - 60
            c.drawString(54, y, line)
            y -= 24
    c.save()


def _write_docx_document(dest: Path, title: str, paragraphs: List[str]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()
    doc.add_heading(title, level=1)
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(str(dest))


def generate_sample_brand_files(docs_dir: Path) -> List[Dict[str, str]]:
    """Create downloadable sample PDF and DOCX brand documents for RAG testing."""
    docs_dir.mkdir(parents=True, exist_ok=True)

    pdf1 = docs_dir / "aether_audio_brand_guidelines.pdf"
    _write_pdf_document(
        pdf1,
        "Aether Audio - Flagship Brand Voice & Guidelines",
        [
            "Brand Identity: Aether Audio builds acoustic instruments for modern listeners who value studio-grade clarity, wireless freedom, and minimalist industrial design.",
            "Brand Tone: Confident, refined, technically credible, and sensory. Highlight precision drivers, adaptive noise cancellation, and tactile materials.",
            "Company Slogans: 'Pure Sound, Unbound.' and 'Engineered for Every Decibel.'",
            "Flagship Product Positioning (Aether Studio Pro Wireless Headphones): Frame as a next-generation acoustic sanctuary for technology and music enthusiasts.",
            "Visual Guidelines: Dark architectural studio lighting, anodized aluminum textures, clean hero product framing without cluttered badges or text overlays.",
            "Restricted Marketing Phrases: Never use 'cheap', 'bargain bin', 'knockoff', 'guaranteed cure for tinnitus', or unverified '100% noise elimination'.",
        ],
    )

    docx1 = docs_dir / "aether_audio_value_campaign_rules.docx"
    _write_docx_document(
        docx1,
        "Aether Audio - Accessible & Value Segment Playbook",
        [
            "Audience Segment: Budget-conscious shoppers seeking dependable wireless headphones and everyday audio gear.",
            "Messaging Rules: Emphasize smart value, long battery endurance, comfort, and powerful sound without overspending.",
            "Approved Copy Example: 'Enjoy powerful sound without spending more. Explore our affordable wireless headphones today.'",
            "Product Focus (Aether Air Lite Wireless Headphones): Highlight 32-hour playback, fast USB-C charging, and lightweight comfort.",
            "Restricted Claims: Never disparage flagship products or promise free lifetime hardware replacements.",
        ],
    )

    pdf2 = docs_dir / "veloce_wear_brand_playbook.pdf"
    _write_pdf_document(
        pdf2,
        "Veloce Wear - Athletic Gear & Smartwatch Brand Guidelines",
        [
            "Brand Identity: Veloce Wear equips endurance runners, cyclists, and everyday movers with lightweight smart wearables and weather-ready apparel.",
            "Brand Tone: Energetic, disciplined, encouraging, and performance-backed.",
            "Company Slogans: 'Outpace Yesterday.' and 'Built for Every Mile.'",
            "Products: Veloce Pace Watch X (dual-band GPS multisport watch) and Veloce Aero Training Jacket (breathable wind-resistant shell).",
            "Restricted Marketing Phrases: Do not make medical diagnostic or clinical health claims. Avoid 'cures injuries' or 'medically certified ECG'.",
            "Visual Direction: Crisp outdoor morning light, dynamic athletic textures, clean hero gear composition with zero embedded promotional text.",
        ],
    )

    # Also export sample products catalog for reference
    (docs_dir / "sample_products.json").write_text(
        json.dumps(SAMPLE_PRODUCTS, indent=2),
        encoding="utf-8",
    )

    return [
        {
            "document_id": "DOC_AETHER_001",
            "brand_name": "Aether Audio",
            "title": "Aether Audio Brand Voice & Flagship Guidelines",
            "filename": pdf1.name,
            "file_type": "pdf",
            "file_path": str(pdf1),
            "document_category": "brand_guidelines",
        },
        {
            "document_id": "DOC_AETHER_002",
            "brand_name": "Aether Audio",
            "title": "Aether Audio Value Segment Playbook",
            "filename": docx1.name,
            "file_type": "docx",
            "file_path": str(docx1),
            "document_category": "marketing_rules",
        },
        {
            "document_id": "DOC_VELOCE_001",
            "brand_name": "Veloce Wear",
            "title": "Veloce Wear Brand & Campaign Playbook",
            "filename": pdf2.name,
            "file_type": "pdf",
            "file_path": str(pdf2),
            "document_category": "brand_guidelines",
        },
    ]


def ensure_seed_data(db: Session, settings: Settings | None = None) -> Dict[str, int]:
    """Seed initial customers, brand documents, and sample campaigns if database is empty."""
    cfg = settings or get_settings()
    summary = {"customers_created": 0, "documents_created": 0, "campaigns_created": 0}

    existing_customers = db.query(Customer).count()
    if existing_customers == 0:
        seed_customers = [
            {
                "customer_id": "CUST001",
                "display_name": "Aarav Mehta",
                "age_group": "25-34",
                "interests": ["technology", "music", "hi-fi audio"],
                "preferred_categories": ["Wireless Headphones", "Smart Audio"],
                "budget_preference": "premium",
                "preferred_channel": "email",
                "behavior_notes": "Researches flagship ANC headphones, reads spatial-audio reviews, prefers minimalist dark aesthetics.",
                "browsing_history": ["Aether Studio Pro Wireless Headphones", "lossless DAC amps", "flagship smartphones"],
                "purchase_history": [
                    {"product": "Smartwatch Ultra", "category": "Wearables", "price_tier": "premium"},
                    {"product": "USB-C Hi-Res Cable", "category": "Audio", "price_tier": "premium"},
                ],
                "engagement_score": 0.91,
            },
            {
                "customer_id": "CUST002",
                "display_name": "Priya Nair",
                "age_group": "18-24",
                "interests": ["budget shopping", "commuting", "podcasts"],
                "preferred_categories": ["Wireless Headphones", "Everyday Tech"],
                "budget_preference": "affordable",
                "preferred_channel": "social_media",
                "behavior_notes": "Compares value-for-money bundles, responds strongly to clear savings and battery life highlights.",
                "browsing_history": ["best budget wireless headphones", "student commuter gear", "Aether Air Lite"],
                "purchase_history": [
                    {"product": "Compact Power Bank 10K", "category": "Accessories", "price_tier": "affordable"}
                ],
                "engagement_score": 0.78,
            },
            {
                "customer_id": "CUST003",
                "display_name": "Marcus Vance",
                "age_group": "35-44",
                "interests": ["marathon running", "fitness tech", "outdoor endurance"],
                "preferred_categories": ["GPS Smartwatches", "Athletic Apparel"],
                "budget_preference": "premium",
                "preferred_channel": "push",
                "behavior_notes": "Trains 5 days a week; values GPS accuracy, battery endurance, and weatherproof fabrics.",
                "browsing_history": ["Veloce Pace Watch X", "breathable running jackets", "hydration vests"],
                "purchase_history": [
                    {"product": "Carbon Trail Shoes", "category": "Footwear", "price_tier": "premium"}
                ],
                "engagement_score": 0.87,
            },
            {
                "customer_id": "CUST004",
                "display_name": "Elena Rostova",
                "age_group": "25-34",
                "interests": ["remote work", "minimalist design", "focus music"],
                "preferred_categories": ["Wireless Earbuds", "Desk Accessories"],
                "budget_preference": "mid-range",
                "preferred_channel": "email",
                "behavior_notes": "Hybrid product designer seeking reliable call clarity and balanced mid-range pricing.",
                "browsing_history": ["Aether Pulse ANC Earbuds", "ergonomic laptop stands"],
                "purchase_history": [
                    {"product": "Mechanical Keyboard Slim", "category": "Desk", "price_tier": "mid-range"}
                ],
                "engagement_score": 0.82,
            },
            {
                "customer_id": "CUST005",
                "display_name": "Daniel Kim",
                "age_group": "45-54",
                "interests": ["cycling", "travel", "luxury audio"],
                "preferred_categories": ["Wireless Headphones", "Travel Gear"],
                "budget_preference": "luxury",
                "preferred_channel": "web",
                "behavior_notes": "Frequent international flyer prioritizing active noise cancellation and flagship materials.",
                "browsing_history": ["first-class travel headphones", "Veloce Aero Training Jacket", "sapphire smartwatches"],
                "purchase_history": [
                    {"product": "Aether Studio Pro Gen 1", "category": "Audio", "price_tier": "premium"}
                ],
                "engagement_score": 0.89,
            },
        ]

        now = datetime.now(timezone.utc)
        for item in seed_customers:
            cust = Customer(
                customer_id=item["customer_id"],
                display_name=item["display_name"],
                age_group=item["age_group"],
                interests=item["interests"],
                preferred_categories=item["preferred_categories"],
                budget_preference=item["budget_preference"],
                preferred_channel=item["preferred_channel"],
                behavior_notes=item["behavior_notes"],
            )
            db.add(cust)
            db.flush()
            db.add(
                CustomerBehavior(
                    customer_pk=cust.id,
                    browsing_history=item["browsing_history"],
                    purchase_history=item["purchase_history"],
                    engagement_score=item["engagement_score"],
                    last_active_at=now - timedelta(hours=2),
                )
            )
            summary["customers_created"] += 1
        db.commit()

    # Seed sample brand documents & ingest into FAISS
    sample_docs_dir = BACKEND_DIR.parent / "docs" / "sample_brand_docs"
    doc_specs = generate_sample_brand_files(sample_docs_dir)
    for spec in doc_specs:
        existing_doc = (
            db.query(BrandDocument)
            .filter(BrandDocument.document_id == spec["document_id"])
            .first()
        )
        if existing_doc is None:
            file_path = Path(spec["file_path"])
            doc = BrandDocument(
                document_id=spec["document_id"],
                brand_name=spec["brand_name"],
                title=spec["title"],
                filename=spec["filename"],
                file_type=spec["file_type"],
                file_path=str(file_path),
                file_size_bytes=file_path.stat().st_size,
                document_category=spec["document_category"],
                ingestion_status="pending",
                chunk_count=0,
                metadata_json={"seeded": True},
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            ingest_brand_document(db, doc, cfg)
            summary["documents_created"] += 1

    # Seed 3 realistic text campaigns if campaigns table is empty
    if db.query(Campaign).count() == 0:
        cust1 = db.query(Customer).filter(Customer.customer_id == "CUST001").first()
        cust2 = db.query(Customer).filter(Customer.customer_id == "CUST002").first()
        cust3 = db.query(Customer).filter(Customer.customer_id == "CUST003").first()

        sample_campaigns = [
            {
                "campaign_id": "CMP_SEED_001",
                "customer": cust1,
                "brand_name": "Aether Audio",
                "product_name": "Aether Studio Pro Wireless Headphones",
                "product_description": SAMPLE_PRODUCTS[0]["product_description"],
                "campaign_type": "New product launch",
                "target_audience": "Hi-fi audio & technology enthusiasts",
                "campaign_objective": "Drive flagship pre-orders among premium audio buyers",
                "preferred_tone": "Premium",
                "headline": "Experience Pure Sound, Unbound with Aether Studio Pro",
                "description": "Crafted with aerospace aluminum and lossless LDAC acoustics, Aether Studio Pro brings studio-grade clarity and adaptive noise cancellation to every listening session.",
                "call_to_action": "Reserve Flagship Edition",
                "hashtags": ["AetherAudio", "StudioPro", "HiFiWireless"],
                "reasoning_summary": "Aligned with Aarav Mehta's premium budget tier, hi-fi audio interests, and recent browsing of flagship DAC and headphone gear.",
                "latency_ms": 1420.5,
                "days_ago": 2,
            },
            {
                "campaign_id": "CMP_SEED_002",
                "customer": cust2,
                "brand_name": "Aether Audio",
                "product_name": "Aether Air Lite Wireless Headphones",
                "product_description": SAMPLE_PRODUCTS[1]["product_description"],
                "campaign_type": "Discount announcement",
                "target_audience": "Value-focused everyday commuters",
                "campaign_objective": "Promote accessible wireless audio for daily commuting",
                "preferred_tone": "Friendly",
                "headline": "Enjoy Powerful Sound Without Spending More",
                "description": "Get 32 hours of crisp wireless audio, fast USB-C charging, and cloud-soft ear cushions built for daily commutes—at an everyday price.",
                "call_to_action": "Shop Value Offer",
                "hashtags": ["SmartAudio", "EverydayValue", "AetherAirLite"],
                "reasoning_summary": "Tailored for Priya Nair's affordable budget preference, commuting interest, and value-first brand rules.",
                "latency_ms": 1185.0,
                "days_ago": 1,
            },
            {
                "campaign_id": "CMP_SEED_003",
                "customer": cust3,
                "brand_name": "Veloce Wear",
                "product_name": "Veloce Pace Watch X",
                "product_description": SAMPLE_PRODUCTS[3]["product_description"],
                "campaign_type": "Product promotion",
                "target_audience": "Endurance runners and multisport athletes",
                "campaign_objective": "Increase conversion among high-engagement endurance athletes",
                "preferred_tone": "Exciting",
                "headline": "Outpace Yesterday with 14-Day Dual-Band GPS Precision",
                "description": "Built for every mile with sapphire durability, live cadence analytics, and two-week battery endurance so your focus stays on the pace.",
                "call_to_action": "Equip Pace Watch X",
                "hashtags": ["OutpaceYesterday", "VeloceWear", "EnduranceTech"],
                "reasoning_summary": "Matched to Marcus Vance's marathon running profile, premium gear preference, and push-channel conciseness.",
                "latency_ms": 1310.2,
                "days_ago": 0,
            },
        ]

        now = datetime.now(timezone.utc)
        for item in sample_campaigns:
            cust = item["customer"]
            if not cust:
                continue
            created = now - timedelta(days=item["days_ago"], hours=1)
            cmp = Campaign(
                campaign_id=item["campaign_id"],
                customer_pk=cust.id,
                customer_id_ref=cust.customer_id,
                customer_name_snapshot=cust.display_name,
                brand_name=item["brand_name"],
                product_name=item["product_name"],
                product_description=item["product_description"],
                campaign_type=item["campaign_type"],
                target_audience=item["target_audience"],
                campaign_objective=item["campaign_objective"],
                preferred_tone=item["preferred_tone"],
                content_language="English",
                modality="text",
                status="completed",
                headline=item["headline"],
                description=item["description"],
                call_to_action=item["call_to_action"],
                hashtags=item["hashtags"],
                reasoning_summary=item["reasoning_summary"],
                image_url=None,
                is_saved=True,
                total_latency_ms=item["latency_ms"],
                created_at=created,
                updated_at=created,
            )
            db.add(cmp)
            db.flush()

            req = GenerationRequest(
                request_id=f"GEN_{item['campaign_id']}",
                campaign_pk=cmp.id,
                customer_pk=cust.id,
                modality="text",
                status="completed",
                text_status="completed",
                image_status="skipped",
                text_model="llama3.1:8b",
                api_latency_ms=item["latency_ms"],
                text_latency_ms=item["latency_ms"],
                total_latency_ms=item["latency_ms"],
                rag_chunks_used=2,
                created_at=created,
                completed_at=created,
            )
            db.add(req)
            db.flush()

            db.add(
                GeneratedAsset(
                    asset_id=f"AST_{item['campaign_id']}",
                    campaign_pk=cmp.id,
                    request_pk=req.id,
                    asset_type="text",
                    model_used="llama3.1:8b",
                    content_json={
                        "headline": item["headline"],
                        "description": item["description"],
                        "call_to_action": item["call_to_action"],
                        "hashtags": item["hashtags"],
                        "reasoning_summary": item["reasoning_summary"],
                    },
                    latency_ms=item["latency_ms"],
                    status="completed",
                    created_at=created,
                )
            )
            summary["campaigns_created"] += 1
        db.commit()

    return summary


if __name__ == "__main__":
    from app.database.session import db_manager
    from app.rag.retriever import brand_retriever

    db_manager.init_engine()
    db_manager.create_tables()
    brand_retriever.initialize()
    with db_manager.session_scope() as session:
        result = ensure_seed_data(session)
        print("Seed summary:", result)
