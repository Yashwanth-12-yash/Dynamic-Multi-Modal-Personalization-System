"""Independent SDXL image generation service supporting ComfyUI, remote SDXL WebUI, Hugging Face Inference, and Replicate."""

import asyncio
import base64
import io
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from PIL import Image, ImageDraw

from app.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger
from app.monitoring.metrics import MODEL_AVAILABILITY_GAUGE
from app.schemas.brand import BrandChunkHit
from app.schemas.generation import StructuredMarketingText
from app.services.fallback import (
    NonRetryableProviderError,
    image_service_breaker,
    retry_with_backoff,
)
from app.services.personalization import PersonalizationContext

logger = get_logger(__name__)

NEGATIVE_PROMPT = (
    "blurry, low quality, distorted product, extra limbs, watermark, signature, "
    "unreadable text, gibberish letters, cluttered typography, overexposed, deformed"
)


@dataclass
class ImageGenerationOutput:
    asset_id: str
    file_path: str
    public_url: str
    prompt_used: str
    model_used: str
    provider: str
    width: int
    height: int
    latency_ms: float
    job_id: Optional[str] = None


class ImageGenerationService:
    """Generates campaign visuals via ComfyUI, Remote SDXL, Hugging Face SDXL, or Replicate SDXL."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @staticmethod
    def build_image_prompt(
        *,
        customer: PersonalizationContext,
        brand_name: str,
        product_name: str,
        product_description: str,
        campaign_type: str,
        campaign_objective: str,
        preferred_tone: str,
        brand_hits: List[BrandChunkHit],
        text_result: Optional[StructuredMarketingText] = None,
    ) -> str:
        """Build a rich, marketing-quality SDXL prompt without unreadable text artifacts."""
        visual_brand_cues = ""
        if brand_hits:
            visual_brand_cues = " ".join(hit.content[:140] for hit in brand_hits[:2])

        mood_hint = f"campaign theme: {text_result.headline}; " if text_result else ""
        interests_hint = ", ".join(customer.interests[:3]) or "modern lifestyle"

        prompt = (
            f"Commercial product photography of {product_name}, {product_description[:160]}. "
            f"Brand aesthetic: {brand_name}, {preferred_tone.lower()} tone, {campaign_type.lower()}. "
            f"{mood_hint}"
            f"Visual style: {customer.visual_style_cues}, tailored for {interests_hint} audience, "
            f"objective: {campaign_objective[:100]}. "
            f"Clean hero product composition, sharp focus, editorial lighting, high detail, 8k photorealistic. "
            f"No text overlays, no watermarks."
        )
        if visual_brand_cues:
            prompt += f" Brand visual context: {visual_brand_cues[:200]}"
        return prompt.strip()

    def _build_comfyui_workflow(self, prompt: str, seed: int) -> Dict[str, Any]:
        """Construct standard ComfyUI SDXL txt2img workflow graph."""
        return {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "cfg": self.settings.image_cfg_scale,
                    "denoise": 1,
                    "latent_image": ["5", 0],
                    "model": ["4", 0],
                    "negative": ["7", 0],
                    "positive": ["6", 0],
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "seed": seed,
                    "steps": self.settings.image_steps,
                },
            },
            "4": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": self.settings.image_model_checkpoint},
            },
            "5": {
                "class_type": "EmptyLatentImage",
                "inputs": {
                    "batch_size": 1,
                    "height": self.settings.image_height,
                    "width": self.settings.image_width,
                },
            },
            "6": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["4", 1], "text": prompt},
            },
            "7": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["4", 1], "text": NEGATIVE_PROMPT},
            },
            "8": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
            },
            "9": {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "dmps_campaign", "images": ["8", 0]},
            },
        }

    def _auth_headers(self, token_override: str = "") -> Dict[str, str]:
        token = (token_override or self.settings.image_api_key).strip()
        return {"Authorization": f"Bearer {token}"} if token else {}

    async def _generate_via_comfyui(self, prompt: str) -> tuple[bytes, Optional[str]]:
        base = self.settings.comfyui_base_url.rstrip("/")
        client_id = str(uuid.uuid4())
        seed = int(time.time() * 1000) % 2_147_483_647
        workflow = self._build_comfyui_workflow(prompt, seed)
        headers = self._auth_headers()

        timeout = httpx.Timeout(self.settings.image_timeout_seconds, connect=3.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            submit_resp = await client.post(
                f"{base}/prompt",
                headers=headers,
                json={"prompt": workflow, "client_id": client_id},
            )
            submit_resp.raise_for_status()
            prompt_id = submit_resp.json().get("prompt_id")
            if not prompt_id:
                raise RuntimeError("ComfyUI did not return a prompt_id.")

            deadline = time.monotonic() + self.settings.image_timeout_seconds
            while time.monotonic() < deadline:
                hist_resp = await client.get(f"{base}/history/{prompt_id}", headers=headers)
                hist_resp.raise_for_status()
                hist = hist_resp.json()
                if prompt_id in hist:
                    outputs = hist[prompt_id].get("outputs", {})
                    for node_output in outputs.values():
                        images = node_output.get("images") or []
                        if images:
                            img_meta = images[0]
                            view_resp = await client.get(
                                f"{base}/view",
                                headers=headers,
                                params={
                                    "filename": img_meta["filename"],
                                    "subfolder": img_meta.get("subfolder", ""),
                                    "type": img_meta.get("type", "output"),
                                },
                            )
                            view_resp.raise_for_status()
                            return view_resp.content, str(prompt_id)
                await asyncio.sleep(1.0)

        raise TimeoutError(f"ComfyUI generation timed out after {self.settings.image_timeout_seconds}s")

    async def _generate_via_remote_sdxl(self, prompt: str) -> tuple[bytes, Optional[str]]:
        base = self.settings.remote_sdxl_base_url.rstrip("/")
        payload = {
            "prompt": prompt,
            "negative_prompt": NEGATIVE_PROMPT,
            "width": self.settings.image_width,
            "height": self.settings.image_height,
            "steps": self.settings.image_steps,
            "cfg_scale": self.settings.image_cfg_scale,
        }
        timeout = httpx.Timeout(self.settings.image_timeout_seconds, connect=4.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base}/sdapi/v1/txt2img",
                headers=self._auth_headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            images = data.get("images") or []
            if not images:
                raise RuntimeError("Remote SDXL API returned no image data.")
            b64_img = images[0].split(",", 1)[-1]
            return base64.b64decode(b64_img), None

    async def _generate_via_huggingface_sdxl(self, prompt: str) -> tuple[bytes, Optional[str]]:
        token = self.settings.hf_api_token.strip()
        if not token:
            raise RuntimeError("HF_API_TOKEN is not configured for huggingface_sdxl provider.")

        url = self.settings.hf_sdxl_base_url.strip()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "image/png",
        }
        payload = {
            "inputs": prompt,
            "parameters": {
                "negative_prompt": NEGATIVE_PROMPT,
                "width": self.settings.image_width,
                "height": self.settings.image_height,
                "num_inference_steps": self.settings.image_steps,
                "guidance_scale": self.settings.image_cfg_scale,
            },
        }
        timeout = httpx.Timeout(self.settings.image_timeout_seconds, connect=5.0)
        deadline = time.monotonic() + self.settings.image_timeout_seconds

        async with httpx.AsyncClient(timeout=timeout) as client:
            while time.monotonic() < deadline:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 503:
                    # Hugging Face serverless model cold-start loading; wait and retry
                    wait_sec = 5.0
                    try:
                        wait_sec = min(float(resp.json().get("estimated_time", 5.0)), 15.0)
                    except Exception:
                        pass
                    await asyncio.sleep(max(1.0, wait_sec))
                    continue
                if resp.status_code in (401, 403):
                    raise NonRetryableProviderError(
                        f"Authentication failed for Hugging Face SDXL (HTTP {resp.status_code}). Check HF_API_TOKEN."
                    )
                if resp.status_code == 402:
                    raise NonRetryableProviderError(
                        "Hugging Face Inference Providers requires pre-paid credits or PRO subscription for SDXL (HTTP 402 Payment Required)."
                    )
                if resp.status_code == 410:
                    raise NonRetryableProviderError(
                        f"Hugging Face SDXL endpoint returned 410 Gone (deprecated/unsupported route: {url})."
                    )
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "")
                if "application/json" in content_type:
                    err_body = resp.json()
                    raise RuntimeError(f"Hugging Face SDXL error: {err_body}")
                return resp.content, None

        raise TimeoutError("Hugging Face SDXL generation timed out waiting for model warm-up.")

    async def _generate_via_replicate_sdxl(self, prompt: str) -> tuple[bytes, Optional[str]]:
        token = self.settings.replicate_api_token.strip()
        if not token:
            raise RuntimeError("REPLICATE_API_TOKEN is not configured for replicate_sdxl provider.")

        base = self.settings.replicate_base_url.rstrip("/")
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        payload = {
            "version": self.settings.replicate_sdxl_version,
            "input": {
                "prompt": prompt,
                "negative_prompt": NEGATIVE_PROMPT,
                "width": self.settings.image_width,
                "height": self.settings.image_height,
                "num_inference_steps": self.settings.image_steps,
                "guidance_scale": self.settings.image_cfg_scale,
            },
        }

        timeout = httpx.Timeout(self.settings.image_timeout_seconds, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            submit_resp = await client.post(f"{base}/predictions", headers=headers, json=payload)
            submit_resp.raise_for_status()
            prediction = submit_resp.json()
            pred_id = prediction.get("id")
            poll_url = (prediction.get("urls") or {}).get("get") or f"{base}/predictions/{pred_id}"

            deadline = time.monotonic() + self.settings.image_timeout_seconds
            while time.monotonic() < deadline:
                poll_resp = await client.get(poll_url, headers=headers)
                poll_resp.raise_for_status()
                state = poll_resp.json()
                status = state.get("status")
                if status == "succeeded":
                    output = state.get("output")
                    image_url = output[0] if isinstance(output, list) and output else output
                    if not isinstance(image_url, str) or not image_url.startswith("http"):
                        raise RuntimeError("Replicate succeeded without returning a valid image URL.")
                    img_resp = await client.get(image_url)
                    img_resp.raise_for_status()
                    return img_resp.content, str(pred_id)
                if status in ("failed", "canceled"):
                    raise RuntimeError(f"Replicate SDXL job {status}: {state.get('error', 'unknown error')}")
                await asyncio.sleep(1.5)

        raise TimeoutError(f"Replicate SDXL generation timed out after {self.settings.image_timeout_seconds}s")

    def _save_image_bytes(self, asset_id: str, image_bytes: bytes) -> tuple[Path, int, int]:
        """Validate downloaded image payload, persist as PNG, and verify saved file integrity."""
        with Image.open(io.BytesIO(image_bytes)) as check_img:
            check_img.verify()

        out_dir = self.settings.generated_assets_path
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{asset_id}.png"
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb_or_rgba = img.convert("RGBA") if img.mode in ("RGBA", "P") else img.convert("RGB")
            width, height = rgb_or_rgba.size
            rgb_or_rgba.save(out_path, format="PNG")

        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"Failed to persist generated PNG asset at {out_path}")
        with Image.open(out_path) as saved_check:
            saved_check.verify()
        return out_path, width, height

    def _generate_synthetic_dev_test_png(self, product_name: str) -> bytes:
        """Used ONLY when IMAGE_ALLOW_SYNTHETIC_DEV_TEST=true in explicit test harnesses."""
        img = Image.new("RGB", (512, 512), color=(15, 23, 42))
        draw = ImageDraw.Draw(img)
        draw.rectangle([24, 24, 488, 488], outline=(59, 130, 246), width=3)
        draw.text((48, 220), f"DEV TEST ASSET: {product_name[:28]}", fill=(226, 232, 240))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    async def check_health(self) -> Dict[str, Any]:
        """Probe configured ComfyUI, Remote SDXL, Hugging Face SDXL, or Replicate service."""
        provider = self.settings.image_provider
        model = self.settings.image_model_checkpoint
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                if provider == "comfyui":
                    resp = await client.get(
                        f"{self.settings.comfyui_base_url.rstrip('/')}/system_stats",
                        headers=self._auth_headers(),
                    )
                    resp.raise_for_status()
                elif provider == "remote_sdxl":
                    resp = await client.get(
                        f"{self.settings.remote_sdxl_base_url.rstrip('/')}/sdapi/v1/sd-models",
                        headers=self._auth_headers(),
                    )
                    resp.raise_for_status()
                elif provider == "huggingface_sdxl":
                    if not self.settings.hf_api_token.strip():
                        raise RuntimeError("HF_API_TOKEN is not configured.")
                    resp = await client.get(
                        "https://huggingface.co/api/whoami-v2",
                        headers={"Authorization": f"Bearer {self.settings.hf_api_token.strip()}"},
                    )
                    resp.raise_for_status()
                    model = "stabilityai/stable-diffusion-xl-base-1.0"
                elif provider == "replicate_sdxl":
                    if not self.settings.replicate_api_token.strip():
                        raise RuntimeError("REPLICATE_API_TOKEN is not configured.")
                    resp = await client.get(
                        f"{self.settings.replicate_base_url.rstrip('/')}/models/stability-ai/sdxl",
                        headers={"Authorization": f"Bearer {self.settings.replicate_api_token.strip()}"},
                    )
                    resp.raise_for_status()
                    model = "stability-ai/sdxl"

            MODEL_AVAILABILITY_GAUGE.labels(service=f"image_{provider}", model=model).set(1)
            return {
                "provider": provider,
                "available": True,
                "model": model,
                "dimensions": f"{self.settings.image_width}x{self.settings.image_height}",
                "circuit": image_service_breaker.status,
            }
        except Exception as exc:
            MODEL_AVAILABILITY_GAUGE.labels(service=f"image_{provider}", model=model).set(0)
            return {
                "provider": provider,
                "available": False,
                "model": model,
                "dimensions": f"{self.settings.image_width}x{self.settings.image_height}",
                "error": str(exc),
                "circuit": image_service_breaker.status,
            }

    async def generate(
        self,
        *,
        customer: PersonalizationContext,
        brand_name: str,
        product_name: str,
        product_description: str,
        campaign_type: str,
        campaign_objective: str,
        preferred_tone: str,
        brand_hits: List[BrandChunkHit],
        text_result: Optional[StructuredMarketingText] = None,
    ) -> ImageGenerationOutput:
        """Generate and store a campaign visual. Never fabricates URLs when provider is offline."""
        prompt = self.build_image_prompt(
            customer=customer,
            brand_name=brand_name,
            product_name=product_name,
            product_description=product_description,
            campaign_type=campaign_type,
            campaign_objective=campaign_objective,
            preferred_tone=preferred_tone,
            brand_hits=brand_hits,
            text_result=text_result,
        )
        start = time.perf_counter()
        asset_id = f"AST_{uuid.uuid4().hex[:12].upper()}"
        provider = self.settings.image_provider

        if not image_service_breaker.allow_request():
            raise ServiceUnavailableError(
                "Image generation service circuit breaker is open because recent requests failed.",
                details={"provider": provider},
            )

        job_id: Optional[str] = None
        try:
            async def _invoke() -> tuple[bytes, Optional[str]]:
                if provider == "remote_sdxl":
                    return await self._generate_via_remote_sdxl(prompt)
                if provider == "huggingface_sdxl":
                    return await self._generate_via_huggingface_sdxl(prompt)
                if provider == "replicate_sdxl":
                    return await self._generate_via_replicate_sdxl(prompt)
                return await self._generate_via_comfyui(prompt)

            (image_bytes, job_id), _ = await retry_with_backoff(
                _invoke,
                max_retries=self.settings.image_max_retries,
                operation_name=f"image_{provider}",
            )
            image_service_breaker.record_success()
            model_used = (
                "stabilityai/stable-diffusion-xl-base-1.0"
                if provider == "huggingface_sdxl"
                else ("stability-ai/sdxl" if provider == "replicate_sdxl" else self.settings.image_model_checkpoint)
            )
            MODEL_AVAILABILITY_GAUGE.labels(service=f"image_{provider}", model=model_used).set(1)
        except Exception as exc:
            image_service_breaker.record_failure()
            MODEL_AVAILABILITY_GAUGE.labels(
                service=f"image_{provider}",
                model=self.settings.image_model_checkpoint,
            ).set(0)
            if self.settings.image_allow_synthetic_dev_test:
                logger.warning("Using IMAGE_ALLOW_SYNTHETIC_DEV_TEST=true fallback image.")
                image_bytes = self._generate_synthetic_dev_test_png(product_name)
                model_used = "synthetic-dev-test"
                provider = "synthetic_dev_test"
            else:
                raise ServiceUnavailableError(
                    f"Image generation service ({provider}) is unavailable: {exc}",
                    details={"provider": provider},
                ) from exc

        out_path, width, height = self._save_image_bytes(asset_id, image_bytes)
        public_url = f"{self.settings.public_assets_base_url.rstrip('/')}/{out_path.name}"
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        return ImageGenerationOutput(
            asset_id=asset_id,
            file_path=str(out_path),
            public_url=public_url,
            prompt_used=prompt,
            model_used=model_used,
            provider=provider,
            width=width,
            height=height,
            latency_ms=latency_ms,
            job_id=job_id,
        )


image_generator = ImageGenerationService()
