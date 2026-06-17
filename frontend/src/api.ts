import type {
  Objection,
  ScenarioBrief,
  ScenarioListItem,
  StartSessionResponse,
} from "./types";

// Empty base => same-origin (Vite proxy handles it in dev).
const BASE = import.meta.env.VITE_API_BASE ?? "";

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} on ${path}`);
  return res.json() as Promise<T>;
}

export function listScenarios(level?: number, persona?: string, lang = "en") {
  const q = new URLSearchParams();
  if (level) q.set("level", String(level));
  if (persona) q.set("persona", persona);
  if (lang && lang !== "en") q.set("lang", lang);
  const qs = q.toString();
  return getJSON<ScenarioListItem[]>(`/scenarios${qs ? `?${qs}` : ""}`);
}

export function getBrief(id: string, lang = "en") {
  const qs = lang && lang !== "en" ? `?lang=${lang}` : "";
  return getJSON<ScenarioBrief>(`/scenarios/${id}/brief${qs}`);
}

export function listObjections(lang = "en") {
  const qs = lang && lang !== "en" ? `?lang=${lang}` : "";
  return getJSON<Objection[]>(`/objections${qs}`);
}

export async function startSession(
  scenarioId: string,
  language: "en" | "de" = "en"
): Promise<StartSessionResponse> {
  const res = await fetch(`${BASE}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario_id: scenarioId, language }),
  });
  if (!res.ok) throw new Error(`Start session failed: ${res.status}`);
  return res.json();
}

export async function endSession(sessionId: string): Promise<void> {
  await fetch(`${BASE}/sessions/${sessionId}`, { method: "DELETE" });
}

// Build the absolute ws:// URL for the control socket from a relative path.
export function controlWsUrl(path: string): string {
  if (BASE) return BASE.replace(/^http/, "ws") + path;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${location.host}${path}`;
}
