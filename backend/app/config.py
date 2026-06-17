"""Central configuration. Everything secret or environment-specific lives here,
sourced from environment variables (loaded from .env at startup).

The app is designed to BOOT CLEANLY with all API keys blank. Calls that need a
key fail with a clear "missing key" error at request time, never at import/boot.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

# Repo root = two levels up from this file (backend/app/config.py -> repo root).
_REPO_ROOT = Path(__file__).resolve().parents[2]
_BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _get_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Plain settings object (no pydantic dependency required to boot)."""

    # --- LLM (OpenRouter, OpenAI-compatible) ---------------------------------
    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "").strip()
    OPENROUTER_BASE_URL: str = os.getenv(
        "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
    ).strip()
    # DeepSeek V4 Flash via OpenRouter. NOTE: confirm the exact slug on the
    # OpenRouter models page; override with LLM_MODEL in .env if it differs.
    LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek/deepseek-v4-flash").strip()

    # Provider routing. Default is "" (blank) so we add NO model suffix and the
    # request defers to your OpenRouter account-level "Default Provider Sort"
    # (set that to "Latency (lowest first)" in the OpenRouter dashboard). A
    # ':nitro'/':floor' suffix here would OVERRIDE that account sort, so leave
    # blank unless you specifically want to force throughput/price.
    #   "throughput" -> ':nitro'  | "price" -> ':floor'  | "" -> account default
    LLM_PROVIDER_SORT: str = os.getenv("LLM_PROVIDER_SORT", "").strip().lower()
    # Optional explicit provider order, comma-separated (e.g. "deepinfra,novita").
    LLM_PROVIDER_ORDER: list[str] = [
        p.strip() for p in os.getenv("LLM_PROVIDER_ORDER", "").split(",") if p.strip()
    ]
    LLM_ALLOW_FALLBACKS: bool = _get_bool("LLM_ALLOW_FALLBACKS", True)
    # Cap output length -> shorter, snappier phone replies + lower token cost.
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "120"))

    # --- ElevenLabs (STT Scribe + TTS + Conversational Agents) ---------------
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "").strip()
    ELEVENLABS_BASE_URL: str = os.getenv(
        "ELEVENLABS_BASE_URL", "https://api.elevenlabs.io"
    ).strip()
    # Optional: reuse a pre-created base agent instead of creating one per session.
    ELEVENLABS_AGENT_ID: str = os.getenv("ELEVENLABS_AGENT_ID", "").strip()

    # --- Content source files (single source of truth) -----------------------
    LIBRARY_PATH: Path = Path(
        os.getenv("LIBRARY_PATH", str(_REPO_ROOT / "Training_Library.xlsx"))
    )
    MASTER_PROMPT_PATH: Path = Path(
        os.getenv("MASTER_PROMPT_PATH", str(_REPO_ROOT / "Master_Prompt.md"))
    )
    PERSONA_VOICES_PATH: Path = Path(
        os.getenv("PERSONA_VOICES_PATH", str(_BACKEND_ROOT / "persona_voices.json"))
    )
    # Built frontend (frontend/dist). When present, the backend serves the SPA
    # from "/" so the whole app is one origin / one URL (no CORS in production).
    FRONTEND_DIST: Path = Path(
        os.getenv("FRONTEND_DIST", str(_REPO_ROOT / "frontend" / "dist"))
    )

    # --- Voice defaults ------------------------------------------------------
    # ElevenLabs "Rachel" public voice id as a safe default; override per persona
    # in persona_voices.json or via env.
    DEFAULT_VOICE_ID: str = os.getenv(
        "DEFAULT_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"
    ).strip()
    # TTS model for ENGLISH agents. ElevenLabs requires a v2 model for English:
    # eleven_flash_v2 (lowest latency) or eleven_turbo_v2 (a touch richer).
    TTS_MODEL_ID: str = os.getenv("TTS_MODEL_ID", "eleven_flash_v2").strip()
    # TTS model for NON-ENGLISH agents (e.g. German). Must be a multilingual
    # model; the English-only *_v2 models won't speak German.
    TTS_MODEL_ID_MULTILINGUAL: str = os.getenv(
        "TTS_MODEL_ID_MULTILINGUAL", "eleven_flash_v2_5"
    ).strip()

    def tts_model_for(self, language: str) -> str:
        """English agents need a v2 model; everything else a multilingual one."""
        return self.TTS_MODEL_ID if language == "en" else self.TTS_MODEL_ID_MULTILINGUAL

    # "Take turn after silence" (seconds): how long the agent waits in silence
    # before it responds. Lower = snappier replies; too low cuts the advisor off
    # mid-pause. Tuned down from the ElevenLabs default of 7s.
    TURN_TIMEOUT: float = float(os.getenv("TURN_TIMEOUT", "3"))

    # --- Languages -----------------------------------------------------------
    # v1 supports English + German. The advisor picks one per call; it drives
    # the agent's language, the TTS model, and the prompt's language line.
    SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "de")
    LANGUAGE_NAMES: dict[str, str] = {"en": "English", "de": "German"}

    # --- Fixed prompt config -------------------------------------------------
    # {{LANGUAGE_NOTES}} text, per language. Briefs stay English (Option A);
    # only the spoken language and UI chrome change.
    LANGUAGE_NOTES_BY_LANG: dict[str, str] = {
        "en": (
            "You're Austrian, so an occasional local reference is fine, "
            "but speak English."
        ),
        "de": (
            "Du bist Österreicher, also sind gelegentliche lokale Anspielungen "
            "in Ordnung, aber sprich durchgehend Deutsch."
        ),
    }

    def language_notes_for(self, language: str) -> str:
        return self.LANGUAGE_NOTES_BY_LANG.get(
            language, self.LANGUAGE_NOTES_BY_LANG["en"]
        )

    def language_name_for(self, language: str) -> str:
        return self.LANGUAGE_NAMES.get(language, "English")

    # Back-compat: the default (English) notes string.
    LANGUAGE_NOTES: str = (
        "You're Austrian, so an occasional local reference is fine, "
        "but speak English."
    )

    # --- Sessions ------------------------------------------------------------
    SESSION_TTL_SECONDS: int = int(os.getenv("SESSION_TTL_SECONDS", "3600"))

    # --- Debug / safety ------------------------------------------------------
    # When False (default), POST /sessions never returns the assembled system
    # prompt to the browser, because it contains Hidden Facts / Pass Criteria /
    # Auto-Fail Triggers (spoilers). Turn on ONLY for local debugging.
    EXPOSE_ASSEMBLED_PROMPT: bool = _get_bool("EXPOSE_ASSEMBLED_PROMPT", False)

    # --- CORS ----------------------------------------------------------------
    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if o.strip()
    ]

    # --- Convenience flags ---------------------------------------------------
    @property
    def llm_configured(self) -> bool:
        return bool(self.OPENROUTER_API_KEY)

    @property
    def voice_configured(self) -> bool:
        return bool(self.ELEVENLABS_API_KEY)


@lru_cache
def get_settings() -> Settings:
    return Settings()
