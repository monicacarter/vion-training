"""Prompt-assembler service.

Given a Scenario (and its linked Persona), populate every {{VARIABLE}} in
Master_Prompt.md per the AUTHORITATIVE mapping and return the fully-rendered
system prompt. Fails loudly (naming the variable) rather than leaving a raw
{{...}} in the output.

Variable -> source (authoritative; overrides the table in Master_Prompt.md):
  PERSONA_NAME         Personas.Name
  AGE                  Personas.Age/Location  -> first comma-part
  LOCATION             Personas.Age/Location  -> second comma-part
  ROLE_DESCRIPTION     Personas.Role/Income   (verbatim)
  CALL_CONTEXT         Scenarios.Setup
  BACKSTORY_HIGHLIGHTS Scenarios.Backstory Highlights
  BACKSTORY_DETAILS    Personas — labeled concat (see _backstory_details)
  EMOTIONAL_STATE      Scenarios.Emotional State
  HIDDEN_FACTS         Scenarios.Hidden Facts
  OBJECTIONS_DEPLOYED  Scenarios.Objections Deployed
  AUTO_FAIL_TRIGGERS   Scenarios.Auto-Fail Triggers
  PASS_CRITERIA        Scenarios.Pass Criteria
  COMPLIANCE_PROFILE   Personas.Compliance Notes
  OPENING_CONTEXT      Scenarios.Opening Context / Mindset
  LANGUAGE_NOTES       fixed config string

There is NO OPENING_LINE: the model opens dynamically from OPENING_CONTEXT.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..data.models import Persona, Scenario

# The 14 placeholders the template must contain. Used for fail-loud validation.
REQUIRED_VARIABLES = {
    "PERSONA_NAME",
    "AGE",
    "LOCATION",
    "ROLE_DESCRIPTION",
    "CALL_CONTEXT",
    "BACKSTORY_HIGHLIGHTS",
    "BACKSTORY_DETAILS",
    "EMOTIONAL_STATE",
    "HIDDEN_FACTS",
    "OBJECTIONS_DEPLOYED",
    "AUTO_FAIL_TRIGGERS",
    "PASS_CRITERIA",
    "COMPLIANCE_PROFILE",
    "OPENING_CONTEXT",
    "LANGUAGE_NAME",
    "LANGUAGE_NOTES",
}

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Z_]+)\s*\}\}")


class AssemblyError(RuntimeError):
    """Raised when a required variable is missing/empty or a placeholder leaks."""


@lru_cache
def _load_template(path_str: str) -> str:
    """Read Master_Prompt.md and extract the fenced prompt body.

    The file wraps the actual template in a ``` code fence, followed by a
    '## VARIABLE DEFINITIONS' doc section. We take only the first fenced block.
    """
    path = Path(path_str)
    if not path.exists():
        raise AssemblyError(f"Master prompt template not found at: {path}")
    text = path.read_text(encoding="utf-8")

    lines = text.splitlines()
    fence_idxs = [i for i, ln in enumerate(lines) if ln.strip() == "```"]
    if len(fence_idxs) >= 2:
        body = lines[fence_idxs[0] + 1 : fence_idxs[1]]
        return "\n".join(body)
    # No fences found — treat the whole file as the template.
    return text


# --- BACKSTORY_DETAILS format -------------------------------------------------
# Labeled concatenation of Persona Family / Holdings / Goal / Pain Point /
# Voice-Tone, in that fixed order, one label per non-empty field, joined by
# spaces. Example:
#   "Family: Married, two adult children. Holdings: EUR 65k savings...
#    Goal: Pension top-up. Pain Point: ... Voice/Tone: Polite, quiet..."
_BACKSTORY_FIELDS: list[tuple[str, str]] = [
    ("Family", "family"),
    ("Holdings", "holdings"),
    ("Goal", "goal"),
    ("Pain Point", "pain_point"),
    ("Voice/Tone", "voice_tone"),
]


def _backstory_details(persona: Persona) -> str:
    parts: list[str] = []
    for label, attr in _BACKSTORY_FIELDS:
        value = getattr(persona, attr, "").strip()
        if value:
            # Ensure each labeled segment ends with a period for clean prose.
            segment = value if value.endswith((".", "!", "?")) else value + "."
            parts.append(f"{label}: {segment}")
    return " ".join(parts)


def build_variables(
    scenario: Scenario, persona: Persona, language: str = "en"
) -> dict[str, str]:
    """Compute the value for every template variable from the joined rows.

    `language` ("en"|"de") drives only the spoken-language lines; all scenario
    and persona content stays as-is (Option A: briefs remain English).
    """
    settings = get_settings()
    return {
        "PERSONA_NAME": persona.name,
        "AGE": persona.age,
        "LOCATION": persona.location,
        "ROLE_DESCRIPTION": persona.role_income,
        "CALL_CONTEXT": scenario.setup,
        "BACKSTORY_HIGHLIGHTS": scenario.backstory_highlights,
        "BACKSTORY_DETAILS": _backstory_details(persona),
        "EMOTIONAL_STATE": scenario.emotional_state,
        "HIDDEN_FACTS": scenario.hidden_facts,
        "OBJECTIONS_DEPLOYED": scenario.objections_deployed,
        "AUTO_FAIL_TRIGGERS": scenario.auto_fail_triggers,
        "PASS_CRITERIA": scenario.pass_criteria,
        "COMPLIANCE_PROFILE": persona.compliance_notes,
        "OPENING_CONTEXT": scenario.opening_context,
        "LANGUAGE_NAME": settings.language_name_for(language),
        "LANGUAGE_NOTES": settings.language_notes_for(language),
    }


def assemble_system_prompt(
    scenario: Scenario, persona: Persona, language: str = "en"
) -> str:
    """Render the full system prompt. Fail loudly on any missing variable."""
    settings = get_settings()
    template = _load_template(str(settings.MASTER_PROMPT_PATH))
    variables = build_variables(scenario, persona, language)

    # 1. Every required variable must have a non-empty value.
    missing = [name for name in REQUIRED_VARIABLES if not variables.get(name, "").strip()]
    if missing:
        raise AssemblyError(
            f"Cannot assemble prompt for scenario {scenario.id} / persona "
            f"{persona.id}: empty value(s) for {', '.join(sorted(missing))}."
        )

    # 2. Substitute every placeholder.
    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise AssemblyError(
                f"Template references unknown variable {{{{{name}}}}} not in "
                f"the assembler mapping (scenario {scenario.id})."
            )
        return variables[name]

    rendered = _PLACEHOLDER_RE.sub(_replace, template)

    # 3. Nothing of the form {{...}} may survive.
    leftover = _PLACEHOLDER_RE.findall(rendered)
    if leftover:
        raise AssemblyError(
            f"Unfilled placeholder(s) remain after assembly for scenario "
            f"{scenario.id}: {', '.join(sorted(set(leftover)))}."
        )

    return rendered
