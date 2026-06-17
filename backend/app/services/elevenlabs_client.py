"""The ONE place ElevenLabs is configured (STT Scribe + TTS + Agents).

Under the hybrid architecture, ElevenLabs Conversational AI ("Agents") runs the
live voice loop: mic -> Scribe STT -> custom LLM (OpenRouter/DeepSeek) -> TTS ->
playback, including turn-taking and barge-in. We do NOT stream audio ourselves.

This module's job is server-side configuration:
  * resolve a persona's voice_id (from persona_voices.json, not the spreadsheet),
  * create a per-session agent carrying the assembled system prompt + the
    OpenRouter custom-LLM block + the chosen voice,
  * mint a short-lived signed URL the browser uses to connect (so the API key
    and the spoiler-laden prompt both stay server-side),
  * tear the agent down when the session ends.

NOTE on API shapes: the ElevenLabs ConvAI payload field names below reflect the
documented agent config. They are isolated here so they can be adjusted in one
place if the API evolves. All network failures surface a clear error.
"""
from __future__ import annotations

import json
from functools import lru_cache

import httpx

from ..config import get_settings
from .llm_client import custom_llm_config


class MissingKeyError(RuntimeError):
    """Raised when ELEVENLABS_API_KEY is blank."""


class VoiceServiceError(RuntimeError):
    """Raised when an ElevenLabs API call fails."""


def is_configured() -> bool:
    return get_settings().voice_configured


# --- Persona -> voice mapping -------------------------------------------------
@lru_cache
def _voice_map() -> dict:
    """Load persona_voices.json. Keyed by persona ID, plus a 'default'."""
    settings = get_settings()
    path = settings.PERSONA_VOICES_PATH
    if not path.exists():
        return {"default": settings.DEFAULT_VOICE_ID}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VoiceServiceError(f"persona_voices.json is invalid JSON: {exc}") from exc
    data.setdefault("default", settings.DEFAULT_VOICE_ID)
    return data


def resolve_voice_id(persona_id: str, language: str = "en") -> str:
    """Persona's configured voice_id, or the documented default fallback.

    persona_voices.json entries may be:
      * a plain string                      -> used for every language
      * {"voice_id": "..."}                 -> used for every language
      * {"en": "...", "de": "..."}          -> per-language (Option A extension)
    Per-language lookup falls back to 'en', then to the global default.
    """
    vm = _voice_map()
    voice = vm.get(persona_id)
    if isinstance(voice, dict):
        voice = voice.get(language) or voice.get("voice_id") or voice.get("en")
    return voice or vm.get("default") or get_settings().DEFAULT_VOICE_ID


def _headers() -> dict:
    settings = get_settings()
    if not settings.voice_configured:
        raise MissingKeyError(
            "ELEVENLABS_API_KEY is blank — set it in .env before starting a call."
        )
    return {"xi-api-key": settings.ELEVENLABS_API_KEY, "Content-Type": "application/json"}


def _build_conversation_config(
    system_prompt: str, voice_id: str, language: str = "en"
) -> dict:
    """Assemble the ElevenLabs agent conversation_config.

    - agent.prompt.prompt  : our fully-assembled persona system prompt.
    - agent.prompt.llm      : 'custom-llm' so the agent reasons via OpenRouter.
    - agent.prompt.custom_llm: OpenRouter base url + DeepSeek model + key.
    - agent.first_message   : "" (empty) so NO scripted opener is injected; the
                              advisor speaks first and the persona reacts, which
                              satisfies the dynamic-opening requirement.
    - asr                   : Scribe (ElevenLabs STT) inside the loop.
    - tts.voice_id          : the resolved per-persona voice.
    """
    settings = get_settings()
    llm = custom_llm_config()  # raises MissingKeyError if OPENROUTER key blank
    return {
        "agent": {
            "prompt": {
                "prompt": system_prompt,
                "llm": "custom-llm",
                "custom_llm": {
                    "url": llm["url"],
                    # model_id carries the routing suffix (e.g. ':nitro') so the
                    # agent's LLM call prefers fast providers and avoids cold spikes.
                    "model_id": llm["model_id"],
                    "api_key": llm["api_key"],
                },
                # Cap reply length -> snappier phone replies + lower token cost.
                "max_tokens": llm["max_tokens"],
            },
            "first_message": "",
            # Drives STT + TTS language. "en" or "de" (Option A).
            "language": language,
        },
        # "Take turn after silence" — lower than the 7s default so the prospect
        # replies sooner. Tune via TURN_TIMEOUT in .env.
        "turn": {"turn_timeout": settings.TURN_TIMEOUT},
        "asr": {"quality": "high"},  # ElevenLabs Scribe
        # English -> flash v2 (lowest latency); German -> a multilingual model
        # (English-only v2 can't speak German). See config.tts_model_for().
        "tts": {"voice_id": voice_id, "model_id": settings.tts_model_for(language)},
    }


async def create_session_agent(
    *, name: str, system_prompt: str, voice_id: str, language: str = "en"
) -> str:
    """Create a per-session ConvAI agent. Returns its agent_id."""
    settings = get_settings()
    url = f"{settings.ELEVENLABS_BASE_URL.rstrip('/')}/v1/convai/agents/create"
    payload = {
        "name": name,
        "conversation_config": _build_conversation_config(
            system_prompt, voice_id, language
        ),
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=_headers(), json=payload)
    if resp.status_code >= 400:
        raise VoiceServiceError(
            f"ElevenLabs agent create failed ({resp.status_code}): {resp.text}"
        )
    data = resp.json()
    agent_id = data.get("agent_id") or data.get("id")
    if not agent_id:
        raise VoiceServiceError(f"Agent create returned no agent_id: {data}")
    return agent_id


async def get_signed_url(agent_id: str) -> str:
    """Short-lived signed URL the browser SDK connects with."""
    settings = get_settings()
    url = (
        f"{settings.ELEVENLABS_BASE_URL.rstrip('/')}"
        f"/v1/convai/conversation/get-signed-url?agent_id={agent_id}"
    )
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(url, headers=_headers())
    if resp.status_code >= 400:
        raise VoiceServiceError(
            f"ElevenLabs signed-url failed ({resp.status_code}): {resp.text}"
        )
    data = resp.json()
    signed = data.get("signed_url")
    if not signed:
        raise VoiceServiceError(f"signed-url response missing signed_url: {data}")
    return signed


async def delete_agent(agent_id: str) -> None:
    """Best-effort teardown of a per-session agent. Never raises on cleanup."""
    settings = get_settings()
    if not settings.voice_configured:
        return
    url = f"{settings.ELEVENLABS_BASE_URL.rstrip('/')}/v1/convai/agents/{agent_id}"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            await client.delete(url, headers=_headers())
    except Exception:  # noqa: BLE001 — cleanup must not break the request path
        pass
