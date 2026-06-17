import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

// v1 supports English + German. The chosen language drives BOTH the UI chrome
// (translated here) and the spoken call language (sent to POST /sessions, which
// configures the ElevenLabs agent's language + TTS model). Scenario/persona
// CONTENT stays English (Option A) — only chrome + the agent's voice change.
export type Language = "en" | "de";

type Dict = Record<string, string>;

const en: Dict = {
  "app.title": "Vion — Sales Training Simulator",
  "nav.train": "Train",
  "nav.objections": "Objection Library",

  "brief.heading": "Brief",
  "brief.pick": "Pick a scenario to see its brief.",

  "objections.heading": "Objection Library ({count})",
  "objections.category": "Category",
  "objections.objection": "Objection",
  "objections.difficulty": "Difficulty",
  "objections.pattern": "Strong Response Pattern",

  "scenarios.heading": "Scenarios",
  "filters.level": "Level",
  "filters.persona": "Persona",
  "filters.all": "All",
  "scenarios.none": "No scenarios match.",

  "brief.level": "Level {level}",
  "brief.loading": "Loading brief…",
  "brief.secondPersona":
    "Note: a second persona ({code}) may be present. v1 role-plays the primary persona only.",
  "brief.hint":
    "You only see the setup — the prospect's hidden facts and the pass/fail criteria are intentionally withheld so the call is a real test.",

  "call.notConnected": "Not connected",
  "call.talking": "Prospect is talking…",
  "call.listeningMuted": "Listening (you are muted)",
  "call.listening": "Listening — go ahead",
  "call.connecting": "Connecting…",
  "call.ready": "Ready",
  "call.starting": "Starting…",
  "call.start": "Start Call",
  "call.mute": "Mute",
  "call.unmute": "Unmute",
  "call.end": "End",
  "call.noKeys": "Live call unavailable — backend is missing API keys.",
  "call.session": "Session {id} · voice {voice}",
  "call.langNote": "This call will be in {lang}.",

  "lang.en": "English",
  "lang.de": "Deutsch",
  "lang.aria": "Language",
};

const de: Dict = {
  "app.title": "Vion — Verkaufstraining-Simulator",
  "nav.train": "Üben",
  "nav.objections": "Einwand-Bibliothek",

  "brief.heading": "Briefing",
  "brief.pick": "Wähle ein Szenario, um das Briefing zu sehen.",

  "objections.heading": "Einwand-Bibliothek ({count})",
  "objections.category": "Kategorie",
  "objections.objection": "Einwand",
  "objections.difficulty": "Schwierigkeit",
  "objections.pattern": "Starkes Antwortmuster",

  "scenarios.heading": "Szenarien",
  "filters.level": "Stufe",
  "filters.persona": "Persona",
  "filters.all": "Alle",
  "scenarios.none": "Keine Szenarien gefunden.",

  "brief.level": "Stufe {level}",
  "brief.loading": "Briefing wird geladen…",
  "brief.secondPersona":
    "Hinweis: Eine zweite Persona ({code}) kann anwesend sein. v1 spielt nur die Hauptpersona.",
  "brief.hint":
    "Du siehst nur den Aufbau — die verborgenen Fakten des Interessenten und die Erfolgs-/Misserfolgskriterien werden bewusst zurückgehalten, damit das Gespräch ein echter Test ist.",

  "call.notConnected": "Nicht verbunden",
  "call.talking": "Interessent spricht…",
  "call.listeningMuted": "Hört zu (du bist stummgeschaltet)",
  "call.listening": "Hört zu — leg los",
  "call.connecting": "Verbindung wird hergestellt…",
  "call.ready": "Bereit",
  "call.starting": "Wird gestartet…",
  "call.start": "Anruf starten",
  "call.mute": "Stumm",
  "call.unmute": "Stumm aus",
  "call.end": "Beenden",
  "call.noKeys": "Live-Anruf nicht verfügbar — im Backend fehlen API-Schlüssel.",
  "call.session": "Sitzung {id} · Stimme {voice}",
  "call.langNote": "Dieses Gespräch wird auf {lang} geführt.",

  "lang.en": "English",
  "lang.de": "Deutsch",
  "lang.aria": "Sprache",
};

const translations: Record<Language, Dict> = { en, de };

interface I18nValue {
  language: Language;
  setLanguage: (l: Language) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nValue | null>(null);
const STORAGE_KEY = "vion.lang";

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(() =>
    localStorage.getItem(STORAGE_KEY) === "de" ? "de" : "en"
  );

  function setLanguage(l: Language) {
    setLanguageState(l);
    localStorage.setItem(STORAGE_KEY, l);
  }

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  function t(key: string, vars?: Record<string, string | number>) {
    let s = translations[language][key] ?? translations.en[key] ?? key;
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        s = s.replace(`{${k}}`, String(v));
      }
    }
    return s;
  }

  return (
    <I18nContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within LanguageProvider");
  return ctx;
}
