"""Open-weight Llama text generation service supporting Ollama, vLLM, Groq, Hugging Face, and OpenAI-compatible GPU endpoints."""

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger
from app.monitoring.metrics import MODEL_AVAILABILITY_GAUGE
from app.schemas.brand import BrandChunkHit
from app.schemas.generation import StructuredMarketingText
from app.services.fallback import (
    NonRetryableProviderError,
    llm_fallback_breaker,
    llm_primary_breaker,
    retry_with_backoff,
)
from app.services.personalization import PersonalizationContext

logger = get_logger(__name__)

JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class TextGenerationOutput:
    payload: StructuredMarketingText
    model_used: str
    provider: str
    prompt_used: str
    latency_ms: float
    used_fallback_model: bool = False
    token_usage: Optional[Dict[str, Any]] = None


class TextGenerationService:
    """Generates structured personalized marketing copy via local or remote open-weight Llama endpoints."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @staticmethod
    def build_prompts(
        *,
        customer: PersonalizationContext,
        brand_name: str,
        product_name: str,
        product_description: str,
        campaign_type: str,
        target_audience: str,
        campaign_objective: str,
        preferred_tone: str,
        content_language: str,
        brand_hits: List[BrandChunkHit],
    ) -> tuple[str, str]:
        """Construct system and user prompts with strict RAG grounding rules."""
        if brand_hits:
            brand_block = "\n\n".join(
                f"[{hit.document_category} | {hit.title} | score={hit.similarity_score:.2f}]\n{hit.content}"
                for hit in brand_hits
            )
            grounding_rule = (
                "Strictly adhere to the retrieved Brand Guidelines above. Respect any restricted "
                "marketing phrases, tone rules, and positioning statements. Do not contradict them."
            )
        else:
            brand_block = "NO BRAND GUIDELINES RETRIEVED."
            grounding_rule = (
                "No company-specific brand guidelines were retrieved. Do NOT invent company slogans, "
                "warranty claims, certifications, or proprietary brand rules."
            )

        system_prompt = (
            "You are a senior AI marketing strategist generating personalized campaign copy.\n"
            "Rules:\n"
            "1. Tailor messaging specifically to the customer's supplied profile, budget preference, "
            "interests, browsing history, and previous purchases. Do not invent customer behaviors.\n"
            "2. " + grounding_rule + "\n"
            "3. Write output in the requested Content Language.\n"
            "4. Never include internal chain-of-thought. Provide only a concise 1-2 sentence "
            "'reasoning_summary' explaining the customer-alignment choices.\n"
            "5. Respond ONLY with a valid JSON object matching this exact schema:\n"
            "{\n"
            '  "headline": "string (4-120 chars)",\n'
            '  "description": "string (concise persuasive marketing copy)",\n'
            '  "call_to_action": "string (short action CTA)",\n'
            '  "hashtags": ["tag1", "tag2", "tag3"],\n'
            '  "reasoning_summary": "string (brief user-facing personalization explanation)"\n'
            "}"
        )

        user_prompt = (
            f"=== BRAND: {brand_name} ===\n"
            f"RETRIEVED BRAND KNOWLEDGE:\n{brand_block}\n\n"
            f"=== CUSTOMER PROFILE ===\n{customer.to_prompt_block()}\n\n"
            f"=== CAMPAIGN BRIEF ===\n"
            f"Product Name: {product_name}\n"
            f"Product Description: {product_description}\n"
            f"Campaign Type: {campaign_type}\n"
            f"Target Audience: {target_audience}\n"
            f"Campaign Objective: {campaign_objective}\n"
            f"Preferred Tone: {preferred_tone}\n"
            f"Content Language: {content_language}\n\n"
            "Return valid JSON only."
        )
        return system_prompt, user_prompt

    @staticmethod
    def _parse_structured_output(raw_text: str) -> StructuredMarketingText:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)

        match = JSON_BLOCK_RE.search(cleaned)
        candidate = match.group(0) if match else cleaned
        data = json.loads(candidate)

        if isinstance(data.get("hashtags"), list):
            data["hashtags"] = [str(tag).lstrip("#").strip() for tag in data["hashtags"] if str(tag).strip()][:8]
        return StructuredMarketingText.model_validate(data)

    def _resolve_openai_compatible_target(self) -> Tuple[str, str, bool]:
        """Return (base_url, api_key, requires_api_key) for OpenAI-compatible providers."""
        provider = self.settings.llm_provider
        if provider == "groq":
            return self.settings.groq_base_url, self.settings.groq_api_key, True
        if provider == "huggingface":
            return self.settings.hf_llm_base_url, self.settings.hf_api_token, True
        if provider == "openai_compatible":
            return self.settings.remote_llm_base_url, self.settings.remote_llm_api_key, False
        return self.settings.vllm_base_url, self.settings.vllm_api_key, False

    async def _call_ollama(self, model: str, system_prompt: str, user_prompt: str) -> Tuple[str, str, Optional[Dict[str, Any]]]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if self.settings.ollama_api_key:
            headers["Authorization"] = f"Bearer {self.settings.ollama_api_key}"

        body: Dict[str, Any] = {
            "model": model,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": self.settings.llm_temperature,
                "num_predict": self.settings.llm_max_tokens,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        timeout = httpx.Timeout(self.settings.llm_timeout_seconds, connect=3.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            payload = resp.json()
            content = payload.get("message", {}).get("content", "")
            if not content:
                raise RuntimeError("Ollama returned an empty response payload.")
            actual_model = str(payload.get("model") or model)
            usage = (
                {
                    "prompt_tokens": payload.get("prompt_eval_count"),
                    "completion_tokens": payload.get("eval_count"),
                }
                if "eval_count" in payload
                else None
            )
            return str(content), actual_model, usage

    async def _call_openai_compatible(
        self, model: str, system_prompt: str, user_prompt: str
    ) -> Tuple[str, str, Optional[Dict[str, Any]]]:
        """Call OpenAI-compatible /chat/completions endpoint (vLLM, Groq, Hugging Face Router)."""
        base_url, api_key, requires_key = self._resolve_openai_compatible_target()
        if requires_key and not api_key.strip():
            raise NonRetryableProviderError(
                f"API key/token is not configured for LLM provider '{self.settings.llm_provider}'."
            )

        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        body: Dict[str, Any] = {
            "model": model,
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        timeout = httpx.Timeout(self.settings.llm_timeout_seconds, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=body)
            if resp.status_code in (401, 403):
                raise NonRetryableProviderError(
                    f"Authentication failed for provider '{self.settings.llm_provider}' (HTTP {resp.status_code}). Check API key configuration."
                )
            if resp.status_code == 402:
                raise NonRetryableProviderError(
                    f"Provider '{self.settings.llm_provider}' requires inference credits or a paid plan (HTTP 402 Payment Required)."
                )
            if resp.status_code == 429:
                retry_after = resp.headers.get("retry-after", "unknown")
                raise RuntimeError(
                    f"Rate limit exceeded for provider '{self.settings.llm_provider}' (HTTP 429, retry-after={retry_after}s)."
                )
            if resp.status_code == 400 and (
                "response_format" in resp.text or "json_validate_failed" in resp.text
            ):
                body.pop("response_format", None)
                body["max_tokens"] = max(self.settings.llm_max_tokens, 1024)
                resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            payload = resp.json()
            choices = payload.get("choices") or []
            if not choices:
                raise RuntimeError(f"{self.settings.llm_provider} returned no choices.")
            content = choices[0].get("message", {}).get("content", "")
            if not content:
                raise RuntimeError(f"{self.settings.llm_provider} returned empty message content.")
            actual_model = str(payload.get("model") or model)
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else None
            return str(content), actual_model, usage

    async def _call_vllm(self, model: str, system_prompt: str, user_prompt: str) -> str:
        """Backward-compatible wrapper invoking OpenAI-compatible /chat/completions."""
        raw, _, _ = await self._call_openai_compatible(model, system_prompt, user_prompt)
        return raw

    async def _invoke_model(
        self, model: str, system_prompt: str, user_prompt: str
    ) -> Tuple[StructuredMarketingText, str, Optional[Dict[str, Any]]]:
        if self.settings.llm_provider == "ollama":
            raw, actual_model, usage = await self._call_ollama(model, system_prompt, user_prompt)
        else:
            raw, actual_model, usage = await self._call_openai_compatible(model, system_prompt, user_prompt)
        return self._parse_structured_output(raw), actual_model, usage

    @staticmethod
    def _dev_template_fallback(
        *,
        customer: PersonalizationContext,
        brand_name: str,
        product_name: str,
        product_description: str,
        campaign_type: str,
        preferred_tone: str,
        brand_hits: List[BrandChunkHit],
    ) -> StructuredMarketingText:
        """Explicit development-only copy builder when LLM_ENABLE_DEV_TEMPLATE_FALLBACK=true."""
        budget = customer.budget_preference
        interest = customer.interests[0] if customer.interests else "lifestyle"
        if budget in ("premium", "luxury"):
            headline = f"Experience Elevated {product_name} Craftsmanship"
            desc = (
                f"Designed for discerning {interest} enthusiasts, {product_name} delivers flagship "
                f"performance aligned with your refined standards. {product_description[:180]}"
            )
            cta = "Explore Flagship Edition"
        elif budget == "affordable":
            headline = f"Smart Everyday Value: {product_name}"
            desc = (
                f"Enjoy reliable performance tailored to your {interest} routine without overspending. "
                f"{product_description[:180]}"
            )
            cta = "Shop Value Offer"
        else:
            headline = f"{product_name} Built for Your {interest.title()} Lifestyle"
            desc = (
                f"Discover balanced quality and {preferred_tone.lower()} design with {product_name} "
                f"for your {campaign_type.lower()} needs. {product_description[:180]}"
            )
            cta = "Discover More"

        rag_note = (
            f"grounded in {len(brand_hits)} {brand_name} brand guideline chunk(s)"
            if brand_hits
            else "without brand-specific rules (no RAG context retrieved)"
        )
        return StructuredMarketingText(
            headline=headline[:240],
            description=desc[:1900],
            call_to_action=cta,
            hashtags=[interest.replace(" ", ""), product_name.split()[0], budget.title()],
            reasoning_summary=(
                f"[DEV-TEMPLATE-FALLBACK] Tailored for {budget} budget, '{interest}' interest, "
                f"and {customer.preferred_channel} channel {rag_note}."
            ),
        )

    async def check_health(self) -> Dict[str, Any]:
        """Probe configured Ollama or hosted/remote OpenAI-compatible Llama endpoint."""
        provider = self.settings.llm_provider
        primary = self.settings.llm_primary_model
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                if provider == "ollama":
                    headers = (
                        {"Authorization": f"Bearer {self.settings.ollama_api_key}"}
                        if self.settings.ollama_api_key
                        else {}
                    )
                    resp = await client.get(
                        f"{self.settings.ollama_base_url.rstrip('/')}/api/tags",
                        headers=headers,
                    )
                    resp.raise_for_status()
                    models = [m.get("name") for m in resp.json().get("models", [])]
                else:
                    base_url, api_key, requires_key = self._resolve_openai_compatible_target()
                    if requires_key and not api_key.strip():
                        raise RuntimeError(f"API key missing for provider '{provider}'")
                    headers = {"Authorization": f"Bearer {api_key.strip()}"} if api_key.strip() else {}
                    resp = await client.get(f"{base_url.rstrip('/')}/models", headers=headers)
                    resp.raise_for_status()
                    models = [m.get("id") for m in resp.json().get("data", [])][:12]

            MODEL_AVAILABILITY_GAUGE.labels(service=f"llm_{provider}", model=primary).set(1)
            return {
                "provider": provider,
                "available": True,
                "primary_model": primary,
                "primary_model_available": primary in models if models else True,
                "fallback_model": self.settings.llm_fallback_model,
                "loaded_models": models,
                "dev_template_fallback_enabled": self.settings.llm_enable_dev_template_fallback,
                "circuit_primary": llm_primary_breaker.status,
                "circuit_fallback": llm_fallback_breaker.status,
            }
        except Exception as exc:
            MODEL_AVAILABILITY_GAUGE.labels(service=f"llm_{provider}", model=primary).set(0)
            return {
                "provider": provider,
                "available": False,
                "primary_model": primary,
                "fallback_model": self.settings.llm_fallback_model,
                "dev_template_fallback_enabled": self.settings.llm_enable_dev_template_fallback,
                "error": str(exc),
                "circuit_primary": llm_primary_breaker.status,
                "circuit_fallback": llm_fallback_breaker.status,
            }

    @staticmethod
    def _unpack_invoke_result(result: Any, default_model: str) -> Tuple[StructuredMarketingText, str, Optional[Dict[str, Any]]]:
        if isinstance(result, tuple):
            parsed, actual_model, usage = result
            return parsed, str(actual_model or default_model), usage
        return result, default_model, None

    async def generate(
        self,
        *,
        customer: PersonalizationContext,
        brand_name: str,
        product_name: str,
        product_description: str,
        campaign_type: str,
        target_audience: str,
        campaign_objective: str,
        preferred_tone: str,
        content_language: str,
        brand_hits: List[BrandChunkHit],
    ) -> TextGenerationOutput:
        """Generate personalized marketing copy using primary model, then fallback model."""
        system_prompt, user_prompt = self.build_prompts(
            customer=customer,
            brand_name=brand_name,
            product_name=product_name,
            product_description=product_description,
            campaign_type=campaign_type,
            target_audience=target_audience,
            campaign_objective=campaign_objective,
            preferred_tone=preferred_tone,
            content_language=content_language,
            brand_hits=brand_hits,
        )
        combined_prompt = f"[SYSTEM]\n{system_prompt}\n\n[USER]\n{user_prompt}"
        start = time.perf_counter()

        primary_err: Optional[Exception] = None
        if llm_primary_breaker.allow_request():
            try:
                raw_res, _ = await retry_with_backoff(
                    lambda: self._invoke_model(self.settings.llm_primary_model, system_prompt, user_prompt),
                    max_retries=self.settings.llm_max_retries,
                    operation_name=f"llm_primary({self.settings.llm_provider}:{self.settings.llm_primary_model})",
                )
                parsed, actual_model, usage = self._unpack_invoke_result(raw_res, self.settings.llm_primary_model)
                llm_primary_breaker.record_success()
                MODEL_AVAILABILITY_GAUGE.labels(
                    service=f"llm_{self.settings.llm_provider}",
                    model=self.settings.llm_primary_model,
                ).set(1)
                return TextGenerationOutput(
                    payload=parsed,
                    model_used=actual_model,
                    provider=self.settings.llm_provider,
                    prompt_used=combined_prompt,
                    latency_ms=round((time.perf_counter() - start) * 1000, 2),
                    used_fallback_model=False,
                    token_usage=usage,
                )
            except Exception as exc:
                primary_err = exc
                llm_primary_breaker.record_failure()
                MODEL_AVAILABILITY_GAUGE.labels(
                    service=f"llm_{self.settings.llm_provider}",
                    model=self.settings.llm_primary_model,
                ).set(0)
                logger.warning("Primary LLM '%s' failed: %s", self.settings.llm_primary_model, exc)
        else:
            primary_err = RuntimeError("Primary LLM circuit breaker is open.")

        # Try configured fallback open-weight model (skip if primary failed due to invalid API key)
        fallback_model = self.settings.llm_fallback_model
        fallback_err: Optional[Exception] = None
        if (
            not isinstance(primary_err, NonRetryableProviderError)
            and fallback_model
            and fallback_model != self.settings.llm_primary_model
            and llm_fallback_breaker.allow_request()
        ):
            try:
                raw_res, _ = await retry_with_backoff(
                    lambda: self._invoke_model(fallback_model, system_prompt, user_prompt),
                    max_retries=max(0, self.settings.llm_max_retries - 1),
                    operation_name=f"llm_fallback({self.settings.llm_provider}:{fallback_model})",
                )
                parsed, actual_model, usage = self._unpack_invoke_result(raw_res, fallback_model)
                llm_fallback_breaker.record_success()
                return TextGenerationOutput(
                    payload=parsed,
                    model_used=actual_model,
                    provider=self.settings.llm_provider,
                    prompt_used=combined_prompt,
                    latency_ms=round((time.perf_counter() - start) * 1000, 2),
                    used_fallback_model=True,
                    token_usage=usage,
                )
            except Exception as exc:
                fallback_err = exc
                llm_fallback_breaker.record_failure()
                logger.warning("Fallback LLM '%s' failed: %s", fallback_model, exc)

        # Explicit dev/test template fallback ONLY when explicitly enabled in configuration
        if self.settings.llm_enable_dev_template_fallback:
            logger.warning("Using explicit LLM_ENABLE_DEV_TEMPLATE_FALLBACK mode (no live LLM server).")
            parsed = self._dev_template_fallback(
                customer=customer,
                brand_name=brand_name,
                product_name=product_name,
                product_description=product_description,
                campaign_type=campaign_type,
                preferred_tone=preferred_tone,
                brand_hits=brand_hits,
            )
            return TextGenerationOutput(
                payload=parsed,
                model_used="dev-template-fallback",
                provider="dev_template",
                prompt_used=combined_prompt,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                used_fallback_model=True,
            )

        if isinstance(primary_err, NonRetryableProviderError):
            raise ServiceUnavailableError(
                str(primary_err),
                details={
                    "provider": self.settings.llm_provider,
                    "primary_model": self.settings.llm_primary_model,
                    "primary_error": str(primary_err),
                },
            )

        raise ServiceUnavailableError(
            f"Text generation service ({self.settings.llm_provider}) unavailable: primary and fallback open-weight LLM calls failed.",
            details={
                "provider": self.settings.llm_provider,
                "primary_model": self.settings.llm_primary_model,
                "primary_error": str(primary_err) if primary_err else None,
                "fallback_model": fallback_model,
                "fallback_error": str(fallback_err) if fallback_err else None,
            },
        )


text_generator = TextGenerationService()
