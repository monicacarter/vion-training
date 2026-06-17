"""Response shapes (DTOs) for the API.

The ScenarioBrief is the spoiler-safe contract for the advisor: it OMITS
Hidden Facts, Pass Criteria, and Auto-Fail Triggers at the server boundary, so
those fields never reach the client even if the UI is bypassed.
"""
from __future__ import annotations

from pydantic import BaseModel

from .data.models import Objection, Persona, Scenario


class PersonaOut(BaseModel):
    id: str
    name: str
    age: str
    location: str
    role: str
    compliance_notes: str

    @classmethod
    def from_persona(cls, p: Persona) -> "PersonaOut":
        return cls(
            id=p.id,
            name=p.name,
            age=p.age,
            location=p.location,
            role=p.role_income,
            compliance_notes=p.compliance_notes,
        )


class ScenarioListItem(BaseModel):
    """List view: enough to browse/filter, plus linked persona name/role.

    Includes second_persona_code (exposed, not silently dropped). Does NOT
    include spoilers — list endpoints stay spoiler-safe too.
    """

    id: str
    level: int
    scenario_type: str
    persona_code: str
    persona_name: str
    persona_role: str
    second_persona_code: str | None = None

    @classmethod
    def build(cls, s: Scenario, persona_name: str, persona_role: str) -> "ScenarioListItem":
        return cls(
            id=s.id,
            level=s.level,
            scenario_type=s.scenario_type,
            persona_code=s.persona_code,
            persona_name=persona_name,
            persona_role=persona_role,
            second_persona_code=s.second_persona_code,
        )


class ScenarioBrief(BaseModel):
    """Spoiler-free brief: only 'what the advisor is walking into'.

    Deliberately EXCLUDES hidden_facts, pass_criteria, auto_fail_triggers.
    """

    id: str
    level: int
    scenario_type: str
    setup: str
    persona_code: str
    persona_name: str
    persona_role: str
    second_persona_code: str | None = None

    @classmethod
    def build(cls, s: Scenario, persona_name: str, persona_role: str) -> "ScenarioBrief":
        return cls(
            id=s.id,
            level=s.level,
            scenario_type=s.scenario_type,
            setup=s.setup,
            persona_code=s.persona_code,
            persona_name=persona_name,
            persona_role=persona_role,
            second_persona_code=s.second_persona_code,
        )


class ObjectionOut(BaseModel):
    category: str
    objection: str
    difficulty: str
    strong_response_pattern: str

    @classmethod
    def from_objection(cls, o: Objection) -> "ObjectionOut":
        return cls(
            category=o.category,
            objection=o.objection,
            difficulty=o.difficulty,
            strong_response_pattern=o.strong_response_pattern,
        )


class StartSessionRequest(BaseModel):
    scenario_id: str
    # Spoken language for this call: "en" or "de" (Option A). Default English.
    language: str = "en"


class VoiceConfigOut(BaseModel):
    voice_id: str
    persona_id: str


class StartSessionResponse(BaseModel):
    session_id: str
    scenario_id: str
    language: str
    status: str
    voice: VoiceConfigOut
    # Browser connects to the ElevenLabs agent with this (key stays server-side).
    agent_id: str | None = None
    signed_url: str | None = None
    # Control WebSocket for start/mute/end + listening/talking status.
    control_ws: str
    # Present only when EXPOSE_ASSEMBLED_PROMPT=true (debug). Contains SPOILERS.
    system_prompt: str | None = None
    # Human-readable note when voice/LLM keys are missing (graceful degradation).
    warning: str | None = None


class TranscriptIn(BaseModel):
    transcript: list[dict]
