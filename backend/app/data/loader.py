"""Parse Training_Library.xlsx into structured data at startup.

No content is hardcoded — the workbook is the single source of truth. The loader
also validates the Scenario -> Persona join and fails loudly on a broken link.
"""
from __future__ import annotations

from pathlib import Path

import openpyxl

from .models import Objection, Persona, Scenario


class LibraryError(RuntimeError):
    """Raised when the workbook is missing, malformed, or has a broken join."""


def _s(value: object) -> str:
    """Normalize a cell to a clean string ('' for blanks)."""
    if value is None:
        return ""
    return str(value).strip()


def _optional(value: object) -> str | None:
    s = _s(value)
    return s or None


class Library:
    """In-memory, read-only view of the three sheets."""

    def __init__(
        self,
        personas: list[Persona],
        scenarios: list[Scenario],
        objections: list[Objection],
    ) -> None:
        self.personas = personas
        self.scenarios = scenarios
        self.objections = objections
        self._personas_by_id = {p.id: p for p in personas}
        self._scenarios_by_id = {s.id: s for s in scenarios}

    # --- Lookups -----------------------------------------------------------
    def get_persona(self, persona_id: str) -> Persona | None:
        return self._personas_by_id.get(persona_id)

    def get_scenario(self, scenario_id: str) -> Scenario | None:
        return self._scenarios_by_id.get(scenario_id)

    def persona_for_scenario(self, scenario: Scenario) -> Persona:
        persona = self._personas_by_id.get(scenario.persona_code)
        if persona is None:
            raise LibraryError(
                f"Scenario {scenario.id} references persona "
                f"'{scenario.persona_code}' which is not in the Personas sheet."
            )
        return persona


def _load_personas(wb: openpyxl.Workbook) -> list[Persona]:
    ws = wb["Personas"]
    rows = list(ws.iter_rows(values_only=True))
    personas: list[Persona] = []
    for raw in rows[1:]:  # skip header
        if not _s(raw[0]):
            continue  # skip fully blank rows
        personas.append(
            Persona(
                id=_s(raw[0]),
                name=_s(raw[1]),
                age_location=_s(raw[2]),
                role_income=_s(raw[3]),
                family=_s(raw[4]),
                holdings=_s(raw[5]),
                goal=_s(raw[6]),
                pain_point=_s(raw[7]),
                voice_tone=_s(raw[8]),
                compliance_notes=_s(raw[9]),
            )
        )
    return personas


def _load_scenarios(wb: openpyxl.Workbook) -> list[Scenario]:
    ws = wb["Scenarios"]
    rows = list(ws.iter_rows(values_only=True))
    scenarios: list[Scenario] = []
    for raw in rows[1:]:
        if not _s(raw[0]):
            continue
        try:
            level = int(raw[1]) if raw[1] is not None else 0
        except (TypeError, ValueError):
            raise LibraryError(
                f"Scenario {raw[0]!r} has a non-integer Level: {raw[1]!r}"
            )
        scenarios.append(
            Scenario(
                id=_s(raw[0]),
                level=level,
                persona_display=_s(raw[2]),
                persona_code=_s(raw[3]),
                second_persona_code=_optional(raw[4]),
                scenario_type=_s(raw[5]),
                setup=_s(raw[6]),
                backstory_highlights=_s(raw[7]),
                hidden_facts=_s(raw[8]),
                emotional_state=_s(raw[9]),
                objections_deployed=_s(raw[10]),
                opening_context=_s(raw[11]),
                auto_fail_triggers=_s(raw[12]),
                pass_criteria=_s(raw[13]),
            )
        )
    return scenarios


def _load_objections(wb: openpyxl.Workbook) -> list[Objection]:
    ws = wb["Objections"]
    rows = list(ws.iter_rows(values_only=True))
    objections: list[Objection] = []
    for raw in rows[1:]:
        if not _s(raw[0]) and not _s(raw[1]):
            continue
        objections.append(
            Objection(
                category=_s(raw[0]),
                objection=_s(raw[1]),
                difficulty=_s(raw[2]),
                strong_response_pattern=_s(raw[3]),
            )
        )
    return objections


def load_library(path: Path) -> Library:
    """Load and validate the workbook. Raises LibraryError on any problem."""
    if not path.exists():
        raise LibraryError(f"Training library not found at: {path}")

    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 — surface any openpyxl failure clearly
        raise LibraryError(f"Could not open workbook {path}: {exc}") from exc

    for sheet in ("Personas", "Scenarios", "Objections"):
        if sheet not in wb.sheetnames:
            raise LibraryError(
                f"Workbook is missing required sheet '{sheet}'. "
                f"Found: {wb.sheetnames}"
            )

    library = Library(
        personas=_load_personas(wb),
        scenarios=_load_scenarios(wb),
        objections=_load_objections(wb),
    )
    wb.close()

    # Validate every scenario's primary join up-front (fail loudly at boot).
    for scenario in library.scenarios:
        library.persona_for_scenario(scenario)

    if not library.personas or not library.scenarios:
        raise LibraryError("Workbook loaded but Personas or Scenarios are empty.")

    return library
