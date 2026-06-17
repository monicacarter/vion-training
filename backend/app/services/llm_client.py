"""The ONE place the LLM provider is configured.

Under the hybrid voice architecture, the persona's "brain" runs as the
ElevenLabs agent's *custom LLM* — an OpenAI-compatible endpoint pointed at
OpenRouter (model: DeepSeek V4 Flash). This module:

  1. Provides `custom_llm_config()` — the block injected into the agent so it
     reasons via OpenRouter/DeepSeek instead of an ElevenLabs built-in model.
  2. Provides a thin direct `chat()` for text-only debugging / a non-voice
     fallback. The voice loop itself does NOT call this — ElevenLabs does.

Swap provider/model/base-url in exactly one place: config.py + this module.
"""
from __future__ import annotations

import httpx

from ..config import get_settings


class MissingKeyError(RuntimeError):
    """Raised when an operation needs a key that is blank in the environment."""


def is_configured() -> bool:
    return get_settings().llm_configured


# --- Provider routing ---------------------------------------------------------
# OpenRouter serves DeepSeek via several providers with very different latency.
# Routing lets us prefer fast ones and avoid the cold-start TTFT spike.
#
# Two equivalent mechanisms, used where each transport allows:
#   * model-id SUFFIX (':nitro' = throughput, ':floor' = price) — works inside
#     the ElevenLabs custom-LLM model_id, where we can't add a request body.
#   * 'provider' BODY field — richer (sort/order/fallbacks); used by direct chat().
_SORT_SUFFIX = {"throughput": ":nitro", "price": ":floor"}


def routed_model() -> str:
    """LLM_MODEL with a routing suffix appended (unless one is already present)."""
    settings = get_settings()
    base = settings.LLM_MODEL
    # Don't double-append if the user already pinned a variant (e.g. ':nitro').
    if ":" in base.split("/")[-1]:
        return base
    return base + _SORT_SUFFIX.get(settings.LLM_PROVIDER_SORT, "")


def provider_preferences() -> dict | None:
    """OpenRouter 'provider' body block for the direct chat() path (or None)."""
    settings = get_settings()
    pref: dict = {"allow_fallbacks": settings.LLM_ALLOW_FALLBACKS}
    if settings.LLM_PROVIDER_SORT:
        pref["sort"] = settings.LLM_PROVIDER_SORT
    if settings.LLM_PROVIDER_ORDER:
        pref["order"] = settings.LLM_PROVIDER_ORDER
    return pref


def custom_llm_config() -> dict:
    """OpenAI-compatible custom-LLM block for the ElevenLabs agent config.

    OpenRouter is OpenAI-compatible, so the agent can call it directly. The key
    is referenced as an ElevenLabs workspace secret (env_var_label) so the key
    lives on ElevenLabs' side, not the browser. Routing is applied via the
    model-id suffix; max_tokens is surfaced for the agent prompt config.
    """
    settings = get_settings()
    if not settings.llm_configured:
        raise MissingKeyError(
            "OPENROUTER_API_KEY is blank — set it in .env before starting a call."
        )
    return {
        "url": settings.OPENROUTER_BASE_URL,
        "model_id": routed_model(),
        "api_key": {"env_var_label": "openrouter_api_key"},
        "max_tokens": settings.LLM_MAX_TOKENS,
    }


async def chat(messages: list[dict], *, temperature: float = 0.8) -> str:
    """Direct OpenRouter chat completion (debugging / non-voice fallback only)."""
    settings = get_settings()
    if not settings.llm_configured:
        raise MissingKeyError(
            "OPENROUTER_API_KEY is blank — cannot reach the LLM."
        )

    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        # Optional OpenRouter attribution headers:
        "HTTP-Referer": "http://localhost",
        "X-Title": "Vion Sales Training Simulator",
    }
    payload: dict = {
        "model": routed_model(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": settings.LLM_MAX_TOKENS,
    }
    prefs = provider_preferences()
    if prefs:
        payload["provider"] = prefs
    url = f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions"
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"]
