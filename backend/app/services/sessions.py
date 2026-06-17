"""Session lifecycle, behind an interface so it can be swapped (e.g. Redis).

A Session is the system-of-record for one training call: the assembled prompt,
the resolved voice_id, the ElevenLabs agent_id, connection/UI state, and the
final transcript handed back for the (out-of-scope) evaluator.

v1 ships an in-memory store with TTL cleanup. Nothing here is process-shared;
for multi-process/persistence, implement SessionStore against Redis.
"""
from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

SessionStatus = Literal["created", "connecting", "active", "ended", "error"]


@dataclass
class Session:
    id: str
    scenario_id: str
    persona_id: str
    language: str
    voice_id: str
    system_prompt: str  # SPOILER-laden; never serialized to the browser by default
    agent_id: str | None = None
    signed_url: str | None = None
    status: SessionStatus = "created"
    # UI state mirrored from the ElevenLabs SDK over the control WS.
    voice_state: Literal["idle", "listening", "talking"] = "idle"
    muted: bool = False
    transcript: list[dict] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_active = time.time()


class SessionStore(ABC):
    @abstractmethod
    def create(self, session: Session) -> Session: ...

    @abstractmethod
    def get(self, session_id: str) -> Session | None: ...

    @abstractmethod
    def update(self, session: Session) -> Session: ...

    @abstractmethod
    def delete(self, session_id: str) -> Session | None: ...

    @abstractmethod
    def cleanup_expired(self, ttl_seconds: int) -> list[Session]: ...


class InMemorySessionStore(SessionStore):
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, session: Session) -> Session:
        self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def update(self, session: Session) -> Session:
        session.touch()
        self._sessions[session.id] = session
        return session

    def delete(self, session_id: str) -> Session | None:
        return self._sessions.pop(session_id, None)

    def cleanup_expired(self, ttl_seconds: int) -> list[Session]:
        """Remove and return sessions idle longer than ttl_seconds."""
        now = time.time()
        expired = [
            s for s in self._sessions.values() if now - s.last_active > ttl_seconds
        ]
        for s in expired:
            self._sessions.pop(s.id, None)
        return expired


def new_session_id() -> str:
    return uuid.uuid4().hex
