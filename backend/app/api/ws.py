"""Control WebSocket: browser <-> FastAPI for session orchestration + UI state.

This is NOT the audio path. The mic/voice runs through the ElevenLabs Agents
conversation (browser SDK <-> ElevenLabs via the signed URL). This socket only
carries control messages and status so the UI can show connection /
listening / talking and drive Start / Mute / End.

Client -> server messages (JSON):
  {"type": "hello"}                         -> ack + current state
  {"type": "status", "state": "listening"}  -> mirror SDK mode (idle|listening|talking)
  {"type": "mute", "muted": true}           -> record mute state
  {"type": "end"}                           -> end the call + tear down the agent

Server -> client messages (JSON):
  {"type": "state", "status": ..., "voice_state": ..., "muted": ...}
  {"type": "error", "message": ...}
"""
from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..services import elevenlabs_client
from ..services.sessions import SessionStore

router = APIRouter()


def _state_msg(session) -> dict:
    return {
        "type": "state",
        "status": session.status,
        "voice_state": session.voice_state,
        "muted": session.muted,
    }


@router.websocket("/ws/sessions/{session_id}")
async def session_control(websocket: WebSocket, session_id: str) -> None:
    store: SessionStore = websocket.app.state.sessions
    await websocket.accept()

    session = store.get(session_id)
    if session is None:
        await websocket.send_json({"type": "error", "message": "unknown session"})
        await websocket.close()
        return

    if session.status in ("created", "connecting"):
        session.status = "active"
    store.update(session)
    await websocket.send_json(_state_msg(session))

    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")

            if mtype == "hello":
                await websocket.send_json(_state_msg(session))

            elif mtype == "status":
                state = msg.get("state")
                if state in ("idle", "listening", "talking"):
                    session.voice_state = state
                    store.update(session)
                await websocket.send_json(_state_msg(session))

            elif mtype == "mute":
                session.muted = bool(msg.get("muted", False))
                store.update(session)
                await websocket.send_json(_state_msg(session))

            elif mtype == "end":
                session.status = "ended"
                session.voice_state = "idle"
                store.update(session)
                await websocket.send_json(_state_msg(session))
                if session.agent_id:
                    await elevenlabs_client.delete_agent(session.agent_id)
                store.delete(session_id)
                await websocket.close()
                return

            else:
                await websocket.send_json(
                    {"type": "error", "message": f"unknown message type: {mtype}"}
                )

    except WebSocketDisconnect:
        # Browser closed the tab; keep the session for TTL cleanup unless ended.
        return
