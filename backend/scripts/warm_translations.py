"""Pre-warm the translation cache for a language (default German).

Translates EVERY string the UI can display — scenario types, persona roles,
scenario setups, and all objection fields — in one batched run, writing them to
backend/translations.<lang>.json. Commit that file (and rebuild/redeploy) so the
deployed app serves all German instantly, with no live translation cost.

Run (from backend/, with OPENROUTER_API_KEY set in .env):
    python -m scripts.warm_translations           # German
    python -m scripts.warm_translations --lang de
"""
from __future__ import annotations

import argparse

from dotenv import load_dotenv

load_dotenv(override=True)

from app.config import get_settings  # noqa: E402
from app.data.loader import load_library  # noqa: E402
from app.services import translator  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="de", help="Target language (e.g. de)")
    args = ap.parse_args()
    lang = args.lang.strip().lower()

    settings = get_settings()
    if lang == "en":
        print("English needs no translation. Pick a non-English --lang.")
        return
    if not settings.llm_configured:
        print("OPENROUTER_API_KEY is blank in .env — cannot translate.")
        return

    lib = load_library(settings.LIBRARY_PATH)

    # Collect every string the frontend renders in the chosen language.
    strings: list[str] = []
    for s in lib.scenarios:
        strings += [s.scenario_type, s.setup]
    for p in lib.personas:
        strings.append(p.role_income)  # persona NAMES stay as-is (proper nouns)
    for o in lib.objections:
        strings += [o.category, o.objection, o.difficulty, o.strong_response_pattern]

    unique = [x for x in dict.fromkeys(s.strip() for s in strings) if x]
    cache_before = len(translator._load_cache(lang))
    print(f"Collected {len(unique)} unique strings; cache has {cache_before} already.")
    print(f"Translating to '{lang}' (this makes OpenRouter calls)…")

    translator.translate_map(unique, lang)  # caches to translations.<lang>.json

    cache_after = len(translator._load_cache(lang))
    path = translator._cache_path(lang)
    print(f"Done. Cache now has {cache_after} entries (+{cache_after - cache_before}).")
    print(f"Wrote {path}. Commit it and redeploy so German is instant for everyone.")

    # Report anything that failed to translate (still English) so you can re-run.
    cache = translator._load_cache(lang)
    missing = [u for u in unique if u not in cache]
    if missing:
        print(f"\n{len(missing)} string(s) did NOT translate (left English) — "
              f"re-run to retry:")
        for m in missing[:10]:
            print("  -", m[:80])


if __name__ == "__main__":
    main()
