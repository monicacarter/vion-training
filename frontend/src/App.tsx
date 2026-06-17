import { useEffect, useState } from "react";
import { listObjections } from "./api";
import CallPanel from "./components/CallPanel";
import LanguageToggle from "./components/LanguageToggle";
import ScenarioBrief from "./components/ScenarioBrief";
import ScenarioList from "./components/ScenarioList";
import { useI18n } from "./i18n";
import type { Objection } from "./types";

export default function App() {
  const { t } = useI18n();
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<"train" | "objections">("train");

  return (
    <div className="app">
      <header>
        <h1>{t("app.title")}</h1>
        <div className="header-right">
          <nav>
            <button
              className={tab === "train" ? "active" : ""}
              onClick={() => setTab("train")}
            >
              {t("nav.train")}
            </button>
            <button
              className={tab === "objections" ? "active" : ""}
              onClick={() => setTab("objections")}
            >
              {t("nav.objections")}
            </button>
          </nav>
          <LanguageToggle />
        </div>
      </header>

      {tab === "train" ? (
        <main className="grid">
          <ScenarioList selectedId={selected} onSelect={setSelected} />
          <section className="panel">
            <h2>{t("brief.heading")}</h2>
            {selected ? (
              <>
                <ScenarioBrief scenarioId={selected} />
                <CallPanel scenarioId={selected} />
              </>
            ) : (
              <p className="empty">{t("brief.pick")}</p>
            )}
          </section>
        </main>
      ) : (
        <main>
          <ObjectionLibrary />
        </main>
      )}
    </div>
  );
}

// Standalone reference library — decoupled from the assembler/scenarios.
function ObjectionLibrary() {
  const { t, language } = useI18n();
  const [objs, setObjs] = useState<Objection[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listObjections(language)
      .then(setObjs)
      .catch((e) => setError(String(e)));
  }, [language]);

  if (error) return <p className="error">{error}</p>;

  return (
    <div className="panel">
      <h2>{t("objections.heading", { count: objs.length })}</h2>
      <table className="objections">
        <thead>
          <tr>
            <th>{t("objections.category")}</th>
            <th>{t("objections.objection")}</th>
            <th>{t("objections.difficulty")}</th>
            <th>{t("objections.pattern")}</th>
          </tr>
        </thead>
        <tbody>
          {objs.map((o, i) => (
            <tr key={i}>
              <td>{o.category}</td>
              <td>{o.objection}</td>
              <td>{o.difficulty}</td>
              <td>{o.strong_response_pattern}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
