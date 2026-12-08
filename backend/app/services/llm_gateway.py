import json
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional
import httpx
from app.config import get_settings


PRICING_PER_1K_TOKENS = {
    "gpt-4o-mini": (0.00015, 0.00060),
    "gpt-4o": (0.0025, 0.010),
    "gemini-2.5-flash": (0.00015, 0.00060),
    "gemini-2.5-pro": (0.00125, 0.0050),
    "claude-3-5-sonnet-latest": (0.0030, 0.0150),
    "ollama": (0.0, 0.0),
    "local-hybrid-nlp": (0.0, 0.0),
}


@dataclass
class LLMResult:
    text: str
    mode: str  # llm | local_nlp
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: float
    retries: int = 0
    error: Optional[str] = None


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4) if text else 0


def _compute_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    in_rate, out_rate = PRICING_PER_1K_TOKENS.get(model, (0.0002, 0.0008))
    return round((tokens_in / 1000.0) * in_rate + (tokens_out / 1000.0) * out_rate, 6)


class LLMGateway:
    """Unified LLM Gateway supporting OpenAI, Gemini, Anthropic, Ollama, and local NLP fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def active_provider(self) -> str:
        pref = (self.settings.llm_provider or "auto").lower()
        if pref == "local":
            return "local"
        if pref == "openai" and self.settings.openai_api_key:
            return "openai"
        if pref == "gemini" and self.settings.gemini_api_key:
            return "gemini"
        if pref == "anthropic" and self.settings.anthropic_api_key:
            return "anthropic"
        if pref == "ollama":
            return "ollama"
        if pref == "auto":
            if self.settings.openai_api_key:
                return "openai"
            if self.settings.gemini_api_key:
                return "gemini"
            if self.settings.anthropic_api_key:
                return "anthropic"
        return "local"

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Optional[Any] = None,
        max_retries: int = 1,
    ) -> LLMResult:
        provider = self.active_provider()
        start = time.perf_counter()
        if provider == "local":
            text = fallback_fn() if fallback_fn else user_prompt[:500]
            latency = (time.perf_counter() - start) * 1000.0
            tin = _estimate_tokens(system_prompt + user_prompt)
            tout = _estimate_tokens(text)
            return LLMResult(
                text=text,
                mode="local_nlp",
                provider="local",
                model="local-hybrid-nlp",
                tokens_in=tin,
                tokens_out=tout,
                cost_usd=0.0,
                latency_ms=round(latency, 2),
            )

        last_err: Optional[str] = None
        for attempt in range(max_retries + 1):
            try:
                text, model_name, tin, tout = self._call_provider(provider, system_prompt, user_prompt)
                latency = (time.perf_counter() - start) * 1000.0
                return LLMResult(
                    text=text,
                    mode="llm",
                    provider=provider,
                    model=model_name,
                    tokens_in=tin,
                    tokens_out=tout,
                    cost_usd=_compute_cost(model_name, tin, tout),
                    latency_ms=round(latency, 2),
                    retries=attempt,
                )
            except Exception as exc:
                last_err = str(exc)

        text = fallback_fn() if fallback_fn else "{}"
        latency = (time.perf_counter() - start) * 1000.0
        tin = _estimate_tokens(system_prompt + user_prompt)
        tout = _estimate_tokens(text)
        return LLMResult(
            text=text,
            mode="local_nlp",
            provider=f"{provider}->local_fallback",
            model="local-hybrid-nlp",
            tokens_in=tin,
            tokens_out=tout,
            cost_usd=0.0,
            latency_ms=round(latency, 2),
            retries=max_retries,
            error=last_err,
        )

    def _call_provider(self, provider: str, system_prompt: str, user_prompt: str):
        if provider == "openai":
            from openai import OpenAI

            client = OpenAI(api_key=self.settings.openai_api_key)
            resp = client.chat.completions.create(
                model=self.settings.openai_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
            )
            text = resp.choices[0].message.content or ""
            tin = getattr(resp.usage, "prompt_tokens", _estimate_tokens(system_prompt + user_prompt))
            tout = getattr(resp.usage, "completion_tokens", _estimate_tokens(text))
            return text, self.settings.openai_model, tin, tout

        if provider == "gemini":
            from google import genai

            client = genai.Client(api_key=self.settings.gemini_api_key)
            resp = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=f"{system_prompt}\n\n{user_prompt}",
            )
            text = resp.text or ""
            tin = _estimate_tokens(system_prompt + user_prompt)
            tout = _estimate_tokens(text)
            return text, self.settings.gemini_model, tin, tout

        if provider == "anthropic":
            from anthropic import Anthropic

            client = Anthropic(api_key=self.settings.anthropic_api_key)
            resp = client.messages.create(
                model=self.settings.anthropic_model,
                max_tokens=1500,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            text = resp.content[0].text if resp.content else ""
            tin = getattr(resp.usage, "input_tokens", _estimate_tokens(system_prompt + user_prompt))
            tout = getattr(resp.usage, "output_tokens", _estimate_tokens(text))
            return text, self.settings.anthropic_model, tin, tout

        if provider == "ollama":
            with httpx.Client(timeout=20.0) as client:
                r = client.post(
                    f"{self.settings.ollama_base_url.rstrip('/')}/api/chat",
                    json={
                        "model": self.settings.ollama_model,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                r.raise_for_status()
                data = r.json()
                text = data.get("message", {}).get("content", "")
                tin = data.get("prompt_eval_count", _estimate_tokens(system_prompt + user_prompt))
                tout = data.get("eval_count", _estimate_tokens(text))
                return text, self.settings.ollama_model, tin, tout

        raise ValueError(f"Unsupported provider: {provider}")
