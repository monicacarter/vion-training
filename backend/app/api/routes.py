"""REST endpoints.

All list/brief endpoints are spoiler-safe. Session start is where the prompt is
assembled and the ElevenLabs agent is configured server-side.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from ..config import get_settings
from ..data.loader import Library
from ..dto import (
    ObjectionOut,
    PersonaOut,
    ScenarioBrief,
    ScenarioListItem,
    StartSessionRequest,
    StartSessionResponse,
    TranscriptIn,
    VoiceConfigOut,
)
from ..services import elevenlabs_client, llm_client, translator
from ..services.assembler import AssemblyError, assemble_system_prompt
from ..services.sessions import Session, SessionStore, new_session_id


def _norm_lang(request: Request, lang: str) -> str:
    """Clamp an arbitrary lang query to a supported one ('en' otherwise)."""
    lang = (lang or "en").lower()
    return lang if lang in get_settings().SUPPORTED_LANGUAGES else "en"

router = APIRouter()


def _library(request: Request) -> Library:
    return request.app.state.library


def _store(request: Request) -> SessionStore:
    return request.app.state.sessions


@router.get("/health")
def health(request: Request) -> dict:
    settings = get_settings()
    lib = _library(request)
    return {
        "status": "ok",
        "personas": len(lib.personas),
        "scenarios": len(lib.scenarios),
        "objections": len(lib.objections),
        "llm_configured": settings.llm_configured,
        "voice_configured": settings.voice_configured,
        "model": settings.LLM_MODEL,
    }


@router.get("/personas", response_model=list[PersonaOut])
def list_personas(request: Request) -> list[PersonaOut]:
    return [PersonaOut.from_persona(p) for p in _library(request).personas]


@router.get("/scenarios", response_model=list[ScenarioListItem])
def list_scenarios(
    request: Request,
    level: int | None = Query(None, ge=1, le=10, description="Filter by difficulty 1-10"),
    persona: str | None = Query(None, description="Filter by persona code, e.g. P2"),
    lang: str = Query("en", description="Translate display content to this language"),
) -> list[ScenarioListItem]:
    lib = _library(request)
    lang = _norm_lang(request, lang)
    items: list[ScenarioListItem] = []
    for s in lib.scenarios:
        if level is not None and s.level != level:
            continue
        if persona is not None and s.persona_code != persona:
            continue
        p = lib.persona_for_scenario(s)
        items.append(ScenarioListItem.build(s, p.name, p.role_income))
    items.sort(key=lambda i: (i.level, i.id))

    # Translate the content fields (scenario type + persona role) if non-English.
    # Persona names are proper nouns and left as-is.
    if lang != "en":
        tr = translator.translate_map(
            [i.scenario_type for i in items] + [i.persona_role for i in items], lang
        )
        for i in items:
            i.scenario_type = tr.get(i.scenario_type, i.scenario_type)
            i.persona_role = tr.get(i.persona_role, i.persona_role)
    return items


@router.get("/scenarios/{scenario_id}/brief", response_model=ScenarioBrief)
def scenario_brief(
    request: Request,
    scenario_id: str,
    lang: str = Query("en", description="Translate the brief to this language"),
) -> ScenarioBrief:
    lib = _library(request)
    lang = _norm_lang(request, lang)
    s = lib.get_scenario(scenario_id)
    if s is None:
        raise HTTPException(404, f"Scenario {scenario_id} not found")
    p = lib.persona_for_scenario(s)
    brief = ScenarioBrief.build(s, p.name, p.role_income)

    if lang != "en":
        tr = translator.translate_map(
            [brief.scenario_type, brief.persona_role, brief.setup], lang
        )
        brief.scenario_type = tr.get(brief.scenario_type, brief.scenario_type)
        brief.persona_role = tr.get(brief.persona_role, brief.persona_role)
        brief.setup = tr.get(brief.setup, brief.setup)
    return brief


@router.get("/objections", response_model=list[ObjectionOut])
def list_objections(
    request: Request,
    category: str | None = Query(None, description="Filter by category"),
    lang: str = Query("en", description="Translate the library to this language"),
) -> list[ObjectionOut]:
    """Standalone reference library — decoupled from the prompt assembler."""
    lang = _norm_lang(request, lang)
    objs = _library(request).objections
    if category:
        objs = [o for o in objs if o.category.lower() == category.lower()]
    out = [ObjectionOut.from_objection(o) for o in objs]

    if lang != "en":
        fields = (
            [o.category for o in out]
            + [o.objection for o in out]
            + [o.difficulty for o in out]
            + [o.strong_response_pattern for o in out]
        )
        tr = translator.translate_map(fields, lang)
        for o in out:
            o.category = tr.get(o.category, o.category)
            o.objection = tr.get(o.objection, o.objection)
            o.difficulty = tr.get(o.difficulty, o.difficulty)
            o.strong_response_pattern = tr.get(
                o.strong_response_pattern, o.strong_response_pattern
            )
    return out


@router.post("/sessions", response_model=StartSessionResponse)
async def start_session(request: Request, body: StartSessionRequest) -> StartSessionResponse:
    settings = get_settings()
    lib = _library(request)
    store = _store(request)

    scenario = lib.get_scenario(body.scenario_id)
    if scenario is None:
        raise HTTPException(404, f"Scenario {body.scenario_id} not found")
    persona = lib.persona_for_scenario(scenario)

    language = body.language.lower()
    if language not in settings.SUPPORTED_LANGUAGES:
        raise HTTPException(
            400,
            f"Unsupported language '{body.language}'. "
            f"Supported: {', '.join(settings.SUPPORTED_LANGUAGES)}.",
        )

    # 1. Assemble the system prompt (fail loudly if any variable is unfillable).
    try:
        system_prompt = assemble_system_prompt(scenario, persona, language)
    except AssemblyError as exc:
        raise HTTPException(500, f"Prompt assembly failed: {exc}") from exc

    # 2. Resolve the persona voice for this language (works even without keys).
    voice_id = elevenlabs_client.resolve_voice_id(persona.id, language)

    # 3. Create the session record up-front.
    session = Session(
        id=new_session_id(),
        scenario_id=scenario.id,
        persona_id=persona.id,
        language=language,
        voice_id=voice_id,
        system_prompt=system_prompt,
    )
    store.create(session)

    warning: str | None = None
    agent_id: str | None = None
    signed_url: str | None = None

    # 4. Configure the ElevenLabs agent server-side IF both keys are present.
    #    Graceful degradation: without keys the session still exists so the app
    #    runs; the live call simply can't start until keys are added.
    if settings.voice_configured and settings.llm_configured:
        try:
            agent_id = await elevenlabs_client.create_session_agent(
                name=f"vion-{scenario.id}-{session.id[:8]}",
                system_prompt=system_prompt,
                voice_id=voice_id,
                language=language,
            )
            signed_url = await elevenlabs_client.get_signed_url(agent_id)
            session.agent_id = agent_id
            session.signed_url = signed_url
            session.status = "connecting"
        except (elevenlabs_client.VoiceServiceError, llm_client.MissingKeyError) as exc:
            session.status = "error"
            warning = f"Voice setup failed: {exc}"
    else:
        missing = []
        if not settings.voice_configured:
            missing.append("ELEVENLABS_API_KEY")
        if not settings.llm_configured:
            missing.append("OPENROUTER_API_KEY")
        warning = (
            f"Session created but the live call is unavailable: missing "
            f"{', '.join(missing)}. Add the key(s) to .env and restart."
        )

    store.update(session)

    return StartSessionResponse(
        session_id=session.id,
        scenario_id=scenario.id,
        language=language,
        status=session.status,
        voice=VoiceConfigOut(voice_id=voice_id, persona_id=persona.id),
        agent_id=agent_id,
        signed_url=signed_url,
        control_ws=f"/ws/sessions/{session.id}",
        system_prompt=system_prompt if settings.EXPOSE_ASSEMBLED_PROMPT else None,
        warning=warning,
    )


@router.post("/sessions/{session_id}/transcript")
def submit_transcript(request: Request, session_id: str, body: TranscriptIn) -> dict:
    """Receive the final transcript from the conversation (for the evaluator)."""
    store = _store(request)
    session = store.get(session_id)
    if session is None:
        raise HTTPException(404, f"Session {session_id} not found")
    session.transcript = body.transcript
    store.update(session)
    return {"status": "stored", "turns": len(body.transcript)}


@router.delete("/sessions/{session_id}")
async def end_session(request: Request, session_id: str) -> dict:
    store = _store(request)
    session = store.get(session_id)
    if session is None:
        raise HTTPException(404, f"Session {session_id} not found")
    if session.agent_id:
        await elevenlabs_client.delete_agent(session.agent_id)
    session.status = "ended"
    store.delete(session_id)
    return {"status": "ended", "session_id": session_id}
