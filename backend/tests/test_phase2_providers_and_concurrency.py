"""Phase 2 tests: remote Llama/SDXL provider protocols, deduplication, async image jobs, and 11-step E2E workflow."""

import asyncio
import io
import json
from pathlib import Path
from typing import Any, Dict

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.config import get_settings
from app.main import create_app
from app.rag.retriever import brand_retriever
from app.services.fallback import image_service_breaker, llm_fallback_breaker, llm_primary_breaker
from app.services.image_generator import image_generator
from app.services.text_generator import text_generator


def _png_bytes(color: tuple[int, int, int] = (59, 130, 246)) -> bytes:
    img = Image.new("RGB", (128, 128), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_pdf(path: Path, lines: list[str]) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    y = 740
    for line in lines:
        c.drawString(48, y, line)
        y -= 20
    c.save()


def test_groq_and_huggingface_openai_protocol_and_no_silent_template(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-key")
    monkeypatch.setattr(settings, "llm_primary_model", "llama-3.1-8b-instant")
    monkeypatch.setattr(settings, "llm_fallback_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(settings, "llm_enable_dev_template_fallback", False)

    client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_GROQ",
            "display_name": "Neha Audio",
            "interests": ["technology", "music"],
            "budget_preference": "premium",
            "preferred_channel": "email",
        },
    )

    seen_models: list[str] = []

    class FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ = (args, kwargs)

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            assert headers and headers.get("Authorization") == "Bearer test-groq-key"
            assert url == "https://api.groq.com/openai/v1/chat/completions"
            assert json is not None
            seen_models.append(json["model"])
            if json["model"] == "llama-3.1-8b-instant":
                return httpx.Response(503, request=httpx.Request("POST", url), text="Upstream busy")
            content = {
                "headline": "Studio Clarity Engineered for Listeners",
                "description": "Precision wireless acoustics calibrated for your premium audio setup.",
                "call_to_action": "Explore Studio Pro",
                "hashtags": ["Audio", "Llama"],
                "reasoning_summary": "Tailored to premium audio buyer profile.",
            }
            import json as _json

            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={"choices": [{"message": {"content": _json.dumps(content)}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    resp = client.post(
        "/api/v1/generate/text",
        json={
            "customer_id": "CUST_GROQ",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro",
            "product_description": "Flagship ANC wireless headphones",
            "campaign_type": "Product promotion",
            "target_audience": "Audiophiles",
            "campaign_objective": "Promote flagship quality",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert seen_models[:2] == ["llama-3.1-8b-instant", "llama-3.1-8b-instant"]
    assert "llama-3.3-70b-versatile" in seen_models
    assert body["text"]["model_provider"] == "groq"
    assert body["text"]["model_used"] == "llama-3.3-70b-versatile"
    assert body["text_latency_ms"] is not None

    # Verify when both primary and fallback fail and dev template fallback is false, it NEVER returns fake template
    llm_primary_breaker.reset()
    llm_fallback_breaker.reset()

    class AlwaysFailClient(FakeAsyncClient):
        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            return httpx.Response(503, request=httpx.Request("POST", url), text="All Groq models unavailable")

    monkeypatch.setattr(httpx, "AsyncClient", AlwaysFailClient)
    fail_resp = client.post(
        "/api/v1/generate/text",
        params={"bypass_cache": True},
        json={
            "customer_id": "CUST_GROQ",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro V2",
            "product_description": "Flagship ANC wireless headphones",
            "campaign_type": "Product promotion",
            "target_audience": "Audiophiles",
            "campaign_objective": "Verify no silent fallback",
            "preferred_tone": "Premium",
            "content_language": "English",
        },
    )
    assert fail_resp.status_code == 200
    assert fail_resp.json()["status"] == "failed"
    assert fail_resp.json()["text"]["status"] == "failed"
    assert fail_resp.json()["text"]["headline"] is None


def test_huggingface_and_replicate_sdxl_polling_and_static_serving(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_IMG",
            "display_name": "Kiran Visual",
            "interests": ["design"],
            "budget_preference": "premium",
        },
    )

    # 1. Test Hugging Face SDXL with 503 cold-start retry -> 200 PNG
    monkeypatch.setattr(settings, "image_provider", "huggingface_sdxl")
    monkeypatch.setattr(settings, "hf_api_token", "hf-test-token")
    hf_calls = {"count": 0}

    class FakeHfClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ = (args, kwargs)

        async def __aenter__(self) -> "FakeHfClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            assert headers and headers["Authorization"] == "Bearer hf-test-token"
            hf_calls["count"] += 1
            if hf_calls["count"] == 1:
                return httpx.Response(
                    503,
                    request=httpx.Request("POST", url),
                    json={"error": "Model loading", "estimated_time": 0.01},
                )
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                content=_png_bytes((37, 99, 235)),
                headers={"content-type": "image/png"},
            )

    async def noop_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(httpx, "AsyncClient", FakeHfClient)
    monkeypatch.setattr(asyncio, "sleep", noop_sleep)

    hf_resp = client.post(
        "/api/v1/generate/image",
        json={
            "customer_id": "CUST_IMG",
            "brand_name": "Aether Audio",
            "product_name": "Aether Studio Pro",
            "product_description": "Over-ear headphones",
            "campaign_type": "Product promotion",
            "target_audience": "Designers",
            "campaign_objective": "Test HF SDXL",
            "preferred_tone": "Minimalist",
        },
    )
    assert hf_resp.status_code == 200
    hf_body = hf_resp.json()
    assert hf_body["status"] == "completed"
    assert hf_body["image"]["model_provider"] == "huggingface_sdxl"
    img_url = hf_body["image"]["image_url"]
    assert img_url.startswith("/assets/AST_")

    # Verify static asset endpoint serves valid PNG bytes
    static_resp = client.get(img_url)
    assert static_resp.status_code == 200
    assert static_resp.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(static_resp.content)) as loaded:
        assert loaded.size == (128, 128)

    # 2. Test Replicate SDXL async prediction create -> poll -> download -> regenerate-image endpoint
    image_service_breaker.reset()
    monkeypatch.setattr(settings, "image_provider", "replicate_sdxl")
    monkeypatch.setattr(settings, "replicate_api_token", "rep-test-token")
    poll_state = {"step": 0}

    class FakeReplicateClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ = (args, kwargs)

        async def __aenter__(self) -> "FakeReplicateClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            assert headers and headers["Authorization"] == "Bearer rep-test-token"
            _ = json
            return httpx.Response(
                201,
                request=httpx.Request("POST", url),
                json={
                    "id": "pred_12345",
                    "status": "starting",
                    "urls": {"get": "https://api.replicate.com/v1/predictions/pred_12345"},
                },
            )

        async def get(self, url: str, headers: Dict[str, str] | None = None):
            _ = headers
            if url.endswith("/pred_12345"):
                poll_state["step"] += 1
                if poll_state["step"] == 1:
                    return httpx.Response(
                        200,
                        request=httpx.Request("GET", url),
                        json={"id": "pred_12345", "status": "processing"},
                    )
                return httpx.Response(
                    200,
                    request=httpx.Request("GET", url),
                    json={
                        "id": "pred_12345",
                        "status": "succeeded",
                        "output": ["https://replicate.delivery/pbxt/mock_sdxl.png"],
                    },
                )
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                content=_png_bytes((124, 58, 237)),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeReplicateClient)
    regen_resp = client.post(f"/api/v1/campaigns/{hf_body['campaign_id']}/regenerate-image")
    assert regen_resp.status_code == 200
    regen_body = regen_resp.json()
    assert regen_body["status"] == "completed"
    assert regen_body["image"]["model_provider"] == "replicate_sdxl"
    assert regen_body["image"]["job_id"] == "pred_12345"
    assert regen_body["image"]["image_url"] != img_url


def test_e2e_11_step_multimodal_workflow_and_idempotency(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "image_provider", "comfyui")

    # 1. Create customer profile
    cust_resp = client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_E2E_01",
            "display_name": "Rohan Sharma",
            "age_group": "25-34",
            "interests": ["technology", "acoustic music"],
            "preferred_categories": ["Wireless Headphones"],
            "budget_preference": "premium",
            "preferred_channel": "email",
            "browsing_history": ["Aether Studio Pro", "lossless DAC"],
        },
    )
    assert cust_resp.status_code == 201

    # 2 & 3 & 4. Upload brand PDF, process PDF, verify FAISS indexing
    pdf_path = tmp_path / "e2e_brand_guide.pdf"
    _create_pdf(
        pdf_path,
        [
            "Aether Audio Flagship Brand Guidelines: Studio clarity and brushed aluminum craft.",
            "Slogan: Pure Sound, Unbound. Restricted phrase: never say cheap.",
        ],
    )
    with pdf_path.open("rb") as fh:
        up_resp = client.post(
            "/api/v1/brand/upload",
            files={"file": ("e2e_brand_guide.pdf", fh, "application/pdf")},
            data={"brand_name": "Aether Audio", "title": "E2E Brand Guide", "auto_process": "true"},
        )
    assert up_resp.status_code == 201
    assert up_resp.json()["ingestion_status"] == "completed"
    assert brand_retriever.total_vectors >= 1

    # 5. Retrieve relevant brand information
    search_resp = client.get(
        "/api/v1/brand/search",
        params={"query": "studio clarity aluminum slogan", "brand_name": "Aether Audio"},
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total_hits"] >= 1

    # Mock Llama + SDXL HTTP responses
    llm_calls = {"count": 0}

    async def fake_llama(model: str, system_prompt: str, user_prompt: str):
        _ = (model, system_prompt, user_prompt)
        llm_calls["count"] += 1
        from app.schemas.generation import StructuredMarketingText

        return StructuredMarketingText(
            headline="Pure Sound, Unbound in Studio Aluminum",
            description="Precision wireless headphones engineered for lossless clarity and refined comfort.",
            call_to_action="Shop Studio Pro",
            hashtags=["AetherAudio", "HiFi"],
            reasoning_summary="Matched premium audio buyer with studio clarity brand rules.",
        )

    async def fake_sdxl(prompt: str):
        assert "Aether Studio Pro" in prompt
        return _png_bytes((15, 118, 110)), "comfy_job_99"

    monkeypatch.setattr(text_generator, "_invoke_model", fake_llama)
    monkeypatch.setattr(image_generator, "_generate_via_comfyui", fake_sdxl)

    # 6 & 7 & 8 & 9. Submit multimodal request with Idempotency-Key
    req_payload = {
        "customer_id": "CUST_E2E_01",
        "brand_name": "Aether Audio",
        "product_name": "Aether Studio Pro",
        "product_description": "Flagship ANC wireless headphones",
        "campaign_type": "New product launch",
        "target_audience": "Audiophiles",
        "campaign_objective": "Launch flagship edition",
        "preferred_tone": "Premium",
        "content_language": "English",
    }
    gen_resp = client.post(
        "/api/v1/generate/multimodal",
        headers={"Idempotency-Key": "idem-e2e-001"},
        json=req_payload,
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["status"] == "completed"
    assert gen_data["text"]["model_provider"] == "groq"
    assert gen_data["image"]["status"] == "completed"
    assert gen_data["text_latency_ms"] is not None
    assert gen_data["image_latency_ms"] is not None

    # Duplicate request with same Idempotency-Key does not invoke LLM again
    dup_resp = client.post(
        "/api/v1/generate/multimodal",
        headers={"Idempotency-Key": "idem-e2e-001"},
        json=req_payload,
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["request_id"] == gen_data["request_id"]
    assert dup_resp.json()["cache_hit"] is True
    assert llm_calls["count"] == 1

    # Verify PNG exists on disk and serves over HTTP
    img_path = Path(settings.generated_assets_path) / Path(gen_data["image"]["image_url"]).name
    assert img_path.exists()
    assert client.get(gen_data["image"]["image_url"]).status_code == 200

    # 10 & 11. Verify Campaign History and persistence across app reload
    hist_resp = client.get("/api/v1/campaigns", params={"search": gen_data["campaign_id"]})
    assert hist_resp.status_code == 200
    assert hist_resp.json()["total"] == 1

    reloaded_app = create_app()
    with TestClient(reloaded_app) as reloaded_client:
        reloaded_cmp = reloaded_client.get(f"/api/v1/campaigns/{gen_data['campaign_id']}")
        assert reloaded_cmp.status_code == 200
        assert reloaded_cmp.json()["headline"] == "Pure Sound, Unbound in Studio Aluminum"
        assert reloaded_cmp.json()["image_url"] == gen_data["image"]["image_url"]


def test_groq_invalid_key_and_rate_limit_handling_without_leaking_secret(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    secret_marker = "gsk_SUPER_SECRET_NEVER_LEAK_THIS_VALUE"
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", secret_marker)
    monkeypatch.setattr(settings, "llm_primary_model", "llama-3.1-8b-instant")
    monkeypatch.setattr(settings, "llm_fallback_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(settings, "llm_max_retries", 2)
    monkeypatch.setattr(settings, "llm_enable_dev_template_fallback", False)

    client.post(
        "/api/v1/users/profile",
        json={
            "customer_id": "CUST_ERR",
            "display_name": "Error Test User",
            "interests": ["tech"],
            "budget_preference": "mid-range",
        },
    )

    # 1. Invalid key (401) must fail fast (1 call, no fallback retries) and never expose key
    auth_calls = {"count": 0}

    class Fake401Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ = (args, kwargs)

        async def __aenter__(self) -> "Fake401Client":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            _ = (headers, json)
            auth_calls["count"] += 1
            return httpx.Response(401, request=httpx.Request("POST", url), json={"error": {"message": "Invalid API Key"}})

    monkeypatch.setattr(httpx, "AsyncClient", Fake401Client)
    resp_401 = client.post(
        "/api/v1/generate/text",
        params={"bypass_cache": True},
        json={
            "customer_id": "CUST_ERR",
            "brand_name": "Aether Audio",
            "product_name": "Aether Pulse",
            "product_description": "Wireless earbuds",
            "campaign_type": "Product promotion",
            "target_audience": "Listeners",
            "campaign_objective": "Test 401 handling",
            "preferred_tone": "Professional",
            "content_language": "English",
        },
    )
    assert resp_401.status_code == 200
    body_401 = resp_401.json()
    assert body_401["status"] == "failed"
    assert auth_calls["count"] == 1
    assert secret_marker not in resp_401.text
    assert "Authentication failed" in body_401["text"]["error"]

    # 2. Rate limit (429) retries with backoff and succeeds when upstream recovers
    llm_primary_breaker.reset()
    llm_fallback_breaker.reset()
    rl_calls = {"count": 0}

    async def noop_sleep(_: float) -> None:
        return None

    class Fake429Then200Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            _ = (args, kwargs)

        async def __aenter__(self) -> "Fake429Then200Client":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Dict[str, str] | None = None, json: Dict[str, Any] | None = None):
            _ = (headers, json)
            rl_calls["count"] += 1
            if rl_calls["count"] == 1:
                return httpx.Response(
                    429,
                    request=httpx.Request("POST", url),
                    headers={"retry-after": "1"},
                    json={"error": {"message": "Rate limit reached"}},
                )
            content = {
                "headline": "Recovered After Rate Limit",
                "description": "Generated cleanly after exponential backoff retry on HTTP 429.",
                "call_to_action": "Shop Now",
                "hashtags": ["Audio"],
                "reasoning_summary": "Verified 429 retry recovery.",
            }
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "model": "qwen/qwen3.8-27b",
                    "usage": {"prompt_tokens": 120, "completion_tokens": 40, "total_tokens": 160},
                    "choices": [{"message": {"content": json_dumps(content)}}],
                },
            )

    import json as _json

    json_dumps = _json.dumps
    monkeypatch.setattr(httpx, "AsyncClient", Fake429Then200Client)
    monkeypatch.setattr(asyncio, "sleep", noop_sleep)

    resp_429 = client.post(
        "/api/v1/generate/text",
        params={"bypass_cache": True},
        json={
            "customer_id": "CUST_ERR",
            "brand_name": "Aether Audio",
            "product_name": "Aether Pulse",
            "product_description": "Wireless earbuds",
            "campaign_type": "Product promotion",
            "target_audience": "Listeners",
            "campaign_objective": "Test 429 retry handling",
            "preferred_tone": "Professional",
            "content_language": "English",
        },
    )
    assert resp_429.status_code == 200
    body_429 = resp_429.json()
    assert body_429["status"] == "completed"
    assert rl_calls["count"] == 2
    assert body_429["text"]["token_usage"]["total_tokens"] == 160
    assert secret_marker not in resp_429.text
