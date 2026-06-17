"""FastAPI application entrypoint.

Boots cleanly even with all API keys blank. On startup it parses
Training_Library.xlsx into memory and starts a background TTL sweeper for
sessions. Missing keys degrade gracefully: REST works, but starting a live call
returns a clear "missing key" warning instead of crashing.
"""
from __future__ import annotations

import asyncio
import contextlib

from dotenv import load_dotenv

# Load .env before importing settings so env vars are visible. override=True so
# .env is authoritative over any stale value lingering in the shell session
# (otherwise a ghost like LLM_PROVIDER_SORT=throughput would silently win).
load_dotenv(override=True)

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .api import routes, ws  # noqa: E402
from .config import get_settings  # noqa: E402
from .data.loader import load_library  # noqa: E402
from .services.sessions import InMemorySessionStore  # noqa: E402


async def _ttl_sweeper(app: FastAPI) -> None:
    settings = get_settings()
    while True:
        await asyncio.sleep(60)
        expired = app.state.sessions.cleanup_expired(settings.SESSION_TTL_SECONDS)
        for s in expired:
            if s.agent_id:
                from .services import elevenlabs_client

                await elevenlabs_client.delete_agent(s.agent_id)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    # Parse the workbook once at startup (single source of truth).
    app.state.library = load_library(settings.LIBRARY_PATH)
    app.state.sessions = InMemorySessionStore()
    sweeper = asyncio.create_task(_ttl_sweeper(app))
    try:
        yield
    finally:
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Vion Sales Training Simulator",
        version="1.0.0",
        description="Backend: prompt assembly + ElevenLabs Agents (DeepSeek via OpenRouter).",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(routes.router)
    app.include_router(ws.router)

    # Serve the built frontend from "/" if present (single-origin production).
    # Mounted LAST so it never shadows the API routes or the control WebSocket.
    dist = settings.FRONTEND_DIST
    if dist.is_dir() and (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")

    return app


app = create_app()
