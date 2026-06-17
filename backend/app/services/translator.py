"""On-the-fly content translation (English -> German), file-cached.

The training library is English. For non-English calls we translate the
*displayed* content fields (scenario type, persona role, setup, objection text)
using the same OpenRouter LLM, and cache every result to disk so each unique
string is translated only once — after that it's instant and free.

Design notes:
- `en` is a pass-through (no translation, no cost).
- Missing keys / LLM failure degrade gracefully: the original English text is
  returned, and failures are NOT cached, so a later attempt can succeed.
- The cache file (backend/translations.<lang>.json) is plain JSON and
  human-editable — correct any wording there and it persists.
- Proper nouns (names, "Vion") and monetary amounts are preserved by the prompt.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from ..config import get_settings

# backend/ root (translator is at backend/app/services/translator.py).
_CACHE_DIR = Path(__file__).resolve().parents[2]
_LANG_NAMES = {"de": "German"}
_CHUNK = 25

# In-memory cache per language, lazily loaded from disk.
_cache: dict[str, dict[str, str]] = {}


def _cache_path(lang: str) -> Path:
    return _CACHE_DIR / f"translations.{lang}.json"


def _load_cache(lang: str) -> dict[str, str]:
    if lang not in _cache:
        path = _cache_path(lang)
        if path.exists():
            try:
                _cache[lang] = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001 — corrupt cache shouldn't crash
                _cache[lang] = {}
        else:
            _cache[lang] = {}
    return _cache[lang]


def _save_cache(lang: str) -> None:
    try:
        _cache_path(lang).write_text(
            json.dumps(_cache[lang], ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
    except Exception:  # noqa: BLE001 — persistence is best-effort
        pass


def _extract_json_array(text: str) -> list | None:
    """Pull a JSON array out of an LLM reply (tolerates code fences/prose)."""
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
        return data if isinstance(data, list) else None
    except Exception:  # noqa: BLE001
        return None


def _llm_translate(texts: list[str], target_lang: str) -> list[str | None]:
    """Translate a chunk via OpenRouter. Returns same-length list (None = failed)."""
    settings = get_settings()
    lang_name = _LANG_NAMES.get(target_lang, target_lang)
    system = (
        "You are a professional translator for a financial sales-training app. "
        f"Translate each string in the JSON array from English to {lang_name}. "
        "Keep proper nouns (person names, company names like 'Vion', 'Anna'), "
        "monetary amounts and numbers exactly as-is. Keep it natural and concise. "
        "Return ONLY a JSON array of translated strings, same length and order."
    )
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(texts, ensure_ascii=False)},
        ],
        "temperature": 0,
    }
    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    url = f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions"
    try:
        with httpx.Client(timeout=60) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001 — network/parse failure -> all None
        return [None] * len(texts)

    arr = _extract_json_array(content)
    if arr is not None and len(arr) == len(texts):
        return [str(x) if x is not None else None for x in arr]
    return [None] * len(texts)


def translate_map(texts: list[str], target_lang: str) -> dict[str, str]:
    """Return {original_text: translated_text} for the given language.

    English is a pass-through. Blanks pass through. Cache hits are free. Misses
    are translated in chunks and cached; anything that fails stays English.
    """
    if target_lang == "en":
        return {t: t for t in texts}

    settings = get_settings()
    cache = _load_cache(target_lang)
    result: dict[str, str] = {}
    missing: list[str] = []

    for original in texts:
        key = (original or "").strip()
        if not key:
            result[original] = original
        elif key in cache:
            result[original] = cache[key]
        else:
            missing.append(key)

    # Unique, order-preserving list of strings we still need.
    unique_missing = list(dict.fromkeys(missing))
    if unique_missing and settings.llm_configured:
        for i in range(0, len(unique_missing), _CHUNK):
            chunk = unique_missing[i : i + _CHUNK]
            translated = _llm_translate(chunk, target_lang)
            # If a whole chunk failed, retry items individually (more robust).
            if all(t is None for t in translated) and len(chunk) > 1:
                translated = [_llm_translate([c], target_lang)[0] for c in chunk]
            for src, tr in zip(chunk, translated):
                if tr:
                    cache[src] = tr
        _save_cache(target_lang)

    # Fill any results not yet set (cache hit after translation, else English).
    for original in texts:
        if original not in result:
            key = (original or "").strip()
            result[original] = cache.get(key, original)
    return result


def t(text: str, target_lang: str) -> str:
    """Translate a single string (convenience wrapper)."""
    return translate_map([text], target_lang).get(text, text)
