import { useEffect, useState } from "react";
import { getBrief } from "../api";
import { useI18n } from "../i18n";
import type { ScenarioBrief as Brief } from "../types";

interface Props {
  scenarioId: string;
}

// Shows ONLY what the advisor is walking into. The backend's /brief endpoint
// already strips Hidden Facts / Pass Criteria / Auto-Fail Triggers, so there is
// nothing spoiler-y to accidentally render here.
export default function ScenarioBrief({ scenarioId }: Props) {
  const { t, language } = useI18n();
  const [brief, setBrief] = useState<Brief | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setBrief(null);
    getBrief(scenarioId, language)
      .then(setBrief)
      .catch((e) => setError(String(e)));
  }, [scenarioId, language]);

  if (error) return <p className="error">{error}</p>;
  if (!brief) return <p>{t("brief.loading")}</p>;

  return (
    <div className="brief">
      <div className="brief-head">
        <span className="badge">{t("brief.level", { level: brief.level })}</span>
        <span className="stype">{brief.scenario_type}</span>
      </div>
      <h3>
        {brief.persona_name} <small>({brief.persona_role})</small>
      </h3>
      <p className="setup">{brief.setup}</p>
      {brief.second_persona_code && (
        <p className="note">
          {t("brief.secondPersona", { code: brief.second_persona_code })}
        </p>
      )}
      <p className="hint">{t("brief.hint")}</p>
    </div>
  );
}
