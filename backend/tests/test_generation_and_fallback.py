"""Tests for personalization, LLM text generation, fallback, image generation, partial success, and concurrency."""

import asyncio
import io
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.schemas.generation import StructuredMarketingText
from app.services.image_generator import image_generator
from app.services.text_generator import text_generator


def _seed_two_contrasting_customers(client: TestClient) -> None:
    client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_PREM",
            "display_name": "Aarav Premium",
            "age_group": "25-34",
            "interests": ["technology", "music"],
            "preferred_categories": ["Wireless Headphones"],
            "budget_preference": "premium",
            "preferred_channel": "email",
            "browsing_history": ["Premium electronic products", "ANC headphones"],
        },
    )
    client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_BUDG",
            "display_name": "Priya Value",
            "age_group": "18-24",
            "interests": ["budget shopping", "commuting"],
            "preferred_categories": ["Wireless Headphones"],
            "budget_preference": "affordable",
            "preferred_channel": "social_media",
            "browsing_history": ["affordable wireless headphones"],
        },
    )


def _valid_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(30, 64, 175))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_text_generation_and_model_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_two_contrasting_customers(client)
    calls: list[str] = []

    async def fake_invoke(model: str, system_prompt: str, user_prompt: str) -> StructuredMarketingText:
        calls.append(model)
        if model == "llama3.1:8b":
            raise ConnectionError("Primary Ollama model offline")
        is_premium = "Budget Preference: premium" in user_prompt
        return StructuredMarketingText(
            headline=(
                "Experience Premium Sound with Next-Gen Wireless Headphones"
                if is_premium
                else "Enjoy Powerful Sound Without Spending More"
            ),
            description=(
                "Precision acoustic engineering tailored to your technology lifestyle."
                if is_premium
                else "Explore our affordable wireless headphones built for everyday value."
            ),
            call_to_action="Shop Flagship" if is_premium else "Shop Value Deal",
            hashtags=["WirelessHeadphones", "Audio"],
            reasoning_summary="Tailored headline and CTA to stored customer budget preference.",
        )

    monkeypatch.setattr(text_generator, "_invoke_model", fake_invoke)

    resp_prem = client.post(
        "/api/v1/generate/text",
        json={
            "customer_id": "CUST_PREM",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro",
            "product_description": "Active noise cancelling wireless headphones",
            "campaign_type": "Product promotion",
            "target_audience": "Audio enthusiasts",
            "campaign_objective": "Promote flagship headphones",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp_prem.status_code == 200
    data_prem = resp_prem.json()
    assert data_prem["status"] == "completed"
    assert "Premium" in data_prem["text"]["headline"]
    assert data_prem["text"]["model_used"] == "llama3.2:3b"  # Fell back from llama3.1:8b!
    assert "llama3.1:8b" in calls and "llama3.2:3b" in calls

    resp_budg = client.post(
        "/api/v1/generate/text",
        json={
            "customer_id": "CUST_BUDG",
            "brand_name": "Aether Audio",
            "product_name": "Aether Air Lite",
            "product_description": "Affordable wireless headphones",
            "campaign_type": "Discount announcement",
            "target_audience": "Budget commuters",
            "campaign_objective": "Drive affordable conversions",
            "preferred_tone": "Friendly",
            "content_language": "English",
        },
    )
    assert resp_budg.status_code == 200
    assert "Without Spending More" in resp_budg.json()["text"]["headline"]


def test_multimodal_partial_success_when_image_service_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_two_contrasting_customers(client)

    async def fake_invoke(model: str, system_prompt: str, user_prompt: str) -> StructuredMarketingText:
        _ = (model, system_prompt, user_prompt)
        return StructuredMarketingText(
            headline="Experience Studio-Grade Wireless Freedom",
            description="Crafted for technology leaders demanding pure acoustic immersion.",
            call_to_action="Shop Now",
            hashtags=["Audio", "Tech"],
            reasoning_summary="Matched premium tech customer profile.",
        )

    async def offline_comfyui(prompt: str) -> bytes:
        _ = prompt
        raise ConnectionError("ComfyUI endpoint unreachable")

    monkeypatch.setattr(text_generator, "_invoke_model", fake_invoke)
    monkeypatch.setattr(image_generator, "_generate_via_comfyui", offline_comfyui)

    resp = client.post(
        "/api/v1/generate/multimodal",
        json={
            "customer_id": "CUST_PREM",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro",
            "product_description": "Wireless ANC headphones",
            "campaign_type": "New product launch",
            "target_audience": "Tech buyers",
            "campaign_objective": "Launch campaign",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partial_success"
    assert body["text"]["status"] == "completed"
    assert body["image"]["status"] == "failed"
    assert body["image"]["image_url"] is None
    assert "unavailable" in body["image"]["error"].lower()


def test_multimodal_full_success_with_real_image_storage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_two_contrasting_customers(client)

    async def fake_invoke(model: str, system_prompt: str, user_prompt: str) -> StructuredMarketingText:
        _ = (model, system_prompt, user_prompt)
        return StructuredMarketingText(
            headline="Precision Wireless Audio",
            description="Built for immersive sound anywhere you work or travel.",
            call_to_action="Order Today",
            hashtags=["Audio"],
            reasoning_summary="Aligned with customer audio preference.",
        )

    async def fake_comfyui(prompt: str) -> tuple[bytes, str]:
        assert "Aether Studio Pro" in prompt
        return _valid_png_bytes(), "comfy_test_job"

    monkeypatch.setattr(text_generator, "_invoke_model", fake_invoke)
    monkeypatch.setattr(image_generator, "_generate_via_comfyui", fake_comfyui)

    resp = client.post(
        "/api/v1/generate/multimodal",
        json={
            "customer_id": "CUST_PREM",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro",
            "product_description": "Wireless ANC headphones",
            "campaign_type": "Product promotion",
            "target_audience": "Music enthusiasts",
            "campaign_objective": "Increase sales",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["image"]["status"] == "completed"
    assert body["image"]["image_url"].startswith("/assets/AST_")

    # Check campaign history & monitoring endpoints reflect real persisted records
    hist = client.get("/api/v1/campaigns").json()
    assert hist["total"] >= 1
    metrics = client.get("/api/v1/metrics").json()
    assert metrics["successful_requests"] >= 1


@pytest.mark.asyncio
async def test_concurrent_generation_requests(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_two_contrasting_customers(client)

    async def fast_invoke(model: str, system_prompt: str, user_prompt: str) -> StructuredMarketingText:
        _ = (model, system_prompt, user_prompt)
        await asyncio.sleep(0.02)
        return StructuredMarketingText(
            headline="Concurrent Personalization Ready",
            description="Generated safely under bounded concurrency semaphore control.",
            call_to_action="Learn More",
            hashtags=["Tech"],
            reasoning_summary="Concurrent profile test.",
        )

    monkeypatch.setattr(text_generator, "_invoke_model", fast_invoke)

    def _send(idx: int) -> Dict[str, Any]:
        r = client.post(
            "/api/v1/generate/text",
            json={
                "customer_id": "CUST_PREM",
                "brand_name": "Aether Audio",
                "product_name": f"Aether Model {idx}",
                "product_description": "Wireless headphones for concurrent load test",
                "campaign_type": "Product promotion",
                "target_audience": "Listeners",
                "campaign_objective": "Test concurrency",
                "preferred_tone": "Professional",
                "content_language": "English",
            },
        )
        return {"status_code": r.status_code, "body": r.json()}

    results = await asyncio.gather(*(asyncio.to_thread(_send, i) for i in range(6)))
    assert all(res["status_code"] == 200 for res in results)
    assert all(res["body"]["status"] == "completed" for res in results)
