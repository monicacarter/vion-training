import { useI18n, type Language } from "../i18n";

// Switches BOTH the UI language and the spoken call language. The next call
// started after switching uses the selected language for the AI prospect.
export default function LanguageToggle() {
  const { language, setLanguage, t } = useI18n();
  const options: [Language, string][] = [
    ["en", t("lang.en")],
    ["de", t("lang.de")],
  ];

  return (
    <div className="lang-toggle" role="group" aria-label={t("lang.aria")}>
      {options.map(([code, label]) => (
        <button
          key={code}
          type="button"
          className={language === code ? "active" : ""}
          aria-pressed={language === code}
          onClick={() => setLanguage(code)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
