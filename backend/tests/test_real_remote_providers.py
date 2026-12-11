"""Optional live-provider integration tests (executed only when real API tokens are configured)."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings


def _has_real_llm_creds() -> bool:
    s = get_settings()
    return bool(
        os.environ.get("RUN_REAL_AI_TESTS") == "1"
        and (
            (s.llm_provider == "groq" and s.groq_api_key.strip())
            or (s.llm_provider == "huggingface" and s.hf_api_token.strip())
            or (s.llm_provider == "vllm" and s.vllm_base_url.strip())
        )
    )


def _has_real_image_creds() -> bool:
    s = get_settings()
    return bool(
        os.environ.get("RUN_REAL_AI_TESTS") == "1"
        and (
            (s.image_provider == "huggingface_sdxl" and s.hf_api_token.strip())
            or (s.image_provider == "replicate_sdxl" and s.replicate_api_token.strip())
        )
    )


@pytest.mark.skipif(
    not _has_real_llm_creds(),
    reason="Set RUN_REAL_AI_TESTS=1 and real LLM credentials (e.g., GROQ_API_KEY) to run live Llama test.",
)
def test_real_hosted_llama_text_generation(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/generate/text",
        params={"bypass_cache": True},
        json={
            "customer_id": "CUST001",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro Wireless Headphones",
            "product_description": "Flagship hybrid ANC wireless headphones with 45-hour battery.",
            "campaign_type": "Product promotion",
            "target_audience": "Audiophiles",
            "campaign_objective": "Promote flagship wireless clarity",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["text"]["model_provider"] != "dev_template"
    assert len(body["text"]["headline"]) >= 4


@pytest.mark.skipif(
    not (_has_real_llm_creds() and _has_real_image_creds()),
    reason="Set RUN_REAL_AI_TESTS=1 plus real LLM and SDXL credentials to run live multimodal test.",
)
def test_real_hosted_multimodal_llama_and_sdxl(client: TestClient) -> None:
    settings = get_settings()
    resp = client.post(
        "/api/v1/generate/multimodal",
        params={"bypass_cache": True},
        json={
            "customer_id": "CUST001",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro Wireless Headphones",
            "product_description": "Matte black aluminum wireless studio headphones on architectural slate.",
            "campaign_type": "New product launch",
            "target_audience": "Technology & music enthusiasts",
            "campaign_objective": "Launch flagship wireless headphones",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["image"]["image_url"].startswith("/assets/")
    saved_path = Path(settings.generated_assets_path) / Path(body["image"]["image_url"]).name
    assert saved_path.exists()
    with Image.open(saved_path) as img:
        img.verify()
