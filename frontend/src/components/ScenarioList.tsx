import { useEffect, useMemo, useState } from "react";
import { listScenarios } from "../api";
import { useI18n } from "../i18n";
import type { ScenarioListItem } from "../types";

interface Props {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export default function ScenarioList({ selectedId, onSelect }: Props) {
  const { t, language } = useI18n();
  const [all, setAll] = useState<ScenarioListItem[]>([]);
  const [level, setLevel] = useState<number | "">("");
  const [persona, setPersona] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  // Re-fetch when the language changes so content comes back translated.
  useEffect(() => {
    listScenarios(undefined, undefined, language)
      .then(setAll)
      .catch((e) => setError(String(e)));
  }, [language]);

  // Filtering is done client-side here for snappiness; the API supports the
  // same level/persona filters server-side (used by listScenarios args).
  const personas = useMemo(() => {
    const map = new Map<string, string>();
    all.forEach((s) => map.set(s.persona_code, s.persona_name));
    return [...map.entries()].sort((a, b) =>
      a[0].localeCompare(b[0], undefined, { numeric: true })
    );
  }, [all]);

  const filtered = all.filter(
    (s) =>
      (level === "" || s.level === level) &&
      (persona === "" || s.persona_code === persona)
  );

  return (
    <div className="panel">
      <h2>{t("scenarios.heading")}</h2>
      <div className="filters">
        <label>
          {t("filters.level")}
          <select
            value={level}
            onChange={(e) =>
              setLevel(e.target.value === "" ? "" : Number(e.target.value))
            }
          >
            <option value="">{t("filters.all")}</option>
            {Array.from({ length: 10 }, (_, i) => i + 1).map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("filters.persona")}
          <select value={persona} onChange={(e) => setPersona(e.target.value)}>
            <option value="">{t("filters.all")}</option>
            {personas.map(([code, name]) => (
              <option key={code} value={code}>
                {code} — {name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <p className="error">{error}</p>}

      <ul className="scenario-list">
        {filtered.map((s) => (
          <li
            key={s.id}
            className={s.id === selectedId ? "selected" : ""}
            onClick={() => onSelect(s.id)}
          >
            <span className="badge">L{s.level}</span>
            <span className="sid">{s.id}</span>
            <span className="stype">{s.scenario_type}</span>
            <span className="sp">
              {s.persona_name}
              {s.second_persona_code ? " (+1)" : ""}
            </span>
          </li>
        ))}
        {filtered.length === 0 && (
          <li className="empty">{t("scenarios.none")}</li>
        )}
      </ul>
    </div>
  );
}
