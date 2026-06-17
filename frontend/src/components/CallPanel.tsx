import { useConversation } from "@elevenlabs/react";
import { useEffect, useRef, useState } from "react";
import { controlWsUrl, endSession, startSession } from "../api";
import { useI18n } from "../i18n";
import type { StartSessionResponse } from "../types";

interface Props {
  scenarioId: string;
}

type VoiceState = "idle" | "listening" | "talking";

export default function CallPanel({ scenarioId }: Props) {
  const { t, language } = useI18n();
  const [session, setSession] = useState<StartSessionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // ElevenLabs Agents conversation. The SDK owns mic capture, STT, turn-taking,
  // barge-in and TTS playback — we only react to its lifecycle/mode.
  const conversation = useConversation({
    onConnect: () => sendStatus("listening"),
    onDisconnect: () => sendStatus("idle"),
    onError: (e: unknown) => setError(String(e)),
  });

  // Derive the UI voice state from the SDK and mirror it to the control WS.
  useEffect(() => {
    if (conversation.status !== "connected") return;
    sendStatus(conversation.isSpeaking ? "talking" : "listening");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversation.isSpeaking, conversation.status]);

  function sendStatus(state: VoiceState) {
    wsRef.current?.send(JSON.stringify({ type: "status", state }));
  }

  // Reset everything if the advisor picks a different scenario mid-setup.
  useEffect(() => {
    return () => {
      void hardStop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenarioId]);

  async function handleStart() {
    setError(null);
    setWarning(null);
    setBusy(true);
    try {
      // Use the currently selected language so the AI prospect speaks it.
      const resp = await startSession(scenarioId, language);
      setSession(resp);

      // Open the control WebSocket (status/mute/end orchestration).
      const ws = new WebSocket(controlWsUrl(resp.control_ws));
      ws.onopen = () => ws.send(JSON.stringify({ type: "hello" }));
      ws.onerror = () => setError("Control socket error.");
      wsRef.current = ws;

      if (resp.signed_url) {
        // Connect the browser straight to the ElevenLabs agent (key stays
        // server-side; we only ever received a short-lived signed URL).
        await conversation.startSession({ signedUrl: resp.signed_url });
      } else {
        // Graceful degradation: no keys yet -> no live call, clear message.
        setWarning(resp.warning ?? t("call.noKeys"));
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  function toggleMute() {
    const next = !muted;
    setMuted(next);
    // Optional SDK mic-mute if available in this version; cast to stay portable.
    (conversation as unknown as { setMicMuted?: (m: boolean) => void }).setMicMuted?.(
      next
    );
    wsRef.current?.send(JSON.stringify({ type: "mute", muted: next }));
  }

  async function hardStop() {
    try {
      await conversation.endSession();
    } catch {
      /* ignore */
    }
    if (session) {
      wsRef.current?.send(JSON.stringify({ type: "end" }));
      await endSession(session.session_id).catch(() => {});
    }
    wsRef.current?.close();
    wsRef.current = null;
  }

  async function handleEnd() {
    setBusy(true);
    await hardStop();
    setSession(null);
    setMuted(false);
    setBusy(false);
  }

  const live = !!session && conversation.status === "connected";
  const voiceState: VoiceState = !live
    ? "idle"
    : conversation.isSpeaking
      ? "talking"
      : "listening";

  return (
    <div className="callpanel">
      <div className="status-row">
        <span className={`dot ${live ? "on" : "off"}`} />
        <span className="status-text">
          {!session
            ? t("call.notConnected")
            : conversation.status === "connected"
              ? voiceState === "talking"
                ? t("call.talking")
                : muted
                  ? t("call.listeningMuted")
                  : t("call.listening")
              : conversation.status === "connecting"
                ? t("call.connecting")
                : t("call.ready")}
        </span>
      </div>

      <div className="controls">
        {!session ? (
          <button className="primary" disabled={busy} onClick={handleStart}>
            {busy ? t("call.starting") : t("call.start")}
          </button>
        ) : (
          <>
            <button onClick={toggleMute} disabled={!live}>
              {muted ? t("call.unmute") : t("call.mute")}
            </button>
            <button className="danger" disabled={busy} onClick={handleEnd}>
              {t("call.end")}
            </button>
          </>
        )}
      </div>

      {!session && (
        <p className="lang-note">
          {t("call.langNote", { lang: t(`lang.${language}`) })}
        </p>
      )}
      {warning && <p className="warning">{warning}</p>}
      {error && <p className="error">{error}</p>}
      {session && (
        <p className="meta">
          {t("call.session", {
            id: session.session_id.slice(0, 8),
            voice: `${session.voice.voice_id.slice(0, 8)}…`,
          })}
        </p>
      )}
    </div>
  );
}
