"""TTS smoke test — is the ElevenLabs key + persona voice_id actually usable?

Calls ElevenLabs Text-to-Speech directly (the same key the agent uses) with a
voice_id resolved from persona_voices.json, and writes out.mp3.

  * out.mp3 plays              -> key + voice are fine; the silence is CLIENT-SIDE
                                  (browser autoplay / output device / playback).
  * 401 Unauthorized           -> ELEVENLABS_API_KEY is wrong.
  * 404 / "voice not found"    -> that voice_id isn't on your account; pick a
                                  voice from your ElevenLabs Voices and put its
                                  id in persona_voices.json.

Run (from backend/):  python -m scripts.tts_check            # uses persona P1
                      python -m scripts.tts_check P2         # try another persona
"""
from __future__ import annotations

import sys

import httpx
from dotenv import load_dotenv

load_dotenv(override=True)  # .env wins over any stale shell var

from app.config import get_settings  # noqa: E402
from app.services import elevenlabs_client  # noqa: E402


def main() -> None:
    settings = get_settings()
    persona_id = sys.argv[1] if len(sys.argv) > 1 else "P1"

    if not settings.voice_configured:
        print("ELEVENLABS_API_KEY is blank in .env — nothing to test.")
        return

    voice_id = elevenlabs_client.resolve_voice_id(persona_id)
    print(f"Persona {persona_id} -> voice_id {voice_id}")

    url = f"{settings.ELEVENLABS_BASE_URL.rstrip('/')}/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": settings.ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "text": "Hello, this is a test of the Vion training voice. Can you hear me?",
        "model_id": "eleven_multilingual_v2",
    }

    with httpx.Client(timeout=30) as client:
        resp = client.post(url, headers=headers, json=payload)

    print(f"HTTP {resp.status_code}")
    if resp.status_code >= 400:
        print("Body:", resp.text[:500])
        return

    with open("out.mp3", "wb") as f:
        f.write(resp.content)
    print(f"Wrote out.mp3 ({len(resp.content)} bytes). Play it to confirm audio.")


if __name__ == "__main__":
    main()
