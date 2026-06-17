"""Structured representations of the three spreadsheet sheets.

These mirror the columns of Training_Library.xlsx exactly. The app reads content
from the workbook at startup; nothing here embeds Vion content.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class Persona(BaseModel):
    """One row of the Personas sheet (the reusable 'who')."""

    id: str = Field(..., description="Persona ID, e.g. 'P2' — the join key.")
    name: str
    age_location: str = Field(..., description="Raw 'Age/Location', e.g. '58, Linz'.")
    role_income: str
    family: str = ""
    holdings: str = ""
    goal: str = ""
    pain_point: str = ""
    voice_tone: str = ""
    compliance_notes: str = ""

    # --- Derived helpers (used by the assembler) ---------------------------
    @property
    def age(self) -> str:
        """First comma-part of Age/Location, e.g. '58'."""
        return self.age_location.split(",", 1)[0].strip()

    @property
    def location(self) -> str:
        """Second comma-part of Age/Location, e.g. 'Linz'. Empty if no comma."""
        parts = self.age_location.split(",", 1)
        return parts[1].strip() if len(parts) > 1 else ""


class Scenario(BaseModel):
    """One row of the Scenarios sheet (the unit of a training call)."""

    id: str = Field(..., description="Scenario ID, e.g. 'S001'.")
    level: int = Field(..., description="Difficulty 1-10 (NOT the Objections Difficulty).")
    persona_display: str = Field("", description="Raw 'Persona' label, e.g. 'P2 – Lisa'.")
    persona_code: str = Field(..., description="Primary persona join key, e.g. 'P2'.")
    second_persona_code: str | None = Field(
        None, description="Optional second persona (v1: exposed but not rendered)."
    )
    scenario_type: str = ""
    setup: str = ""
    backstory_highlights: str = ""
    hidden_facts: str = ""  # SPOILER
    emotional_state: str = ""
    objections_deployed: str = ""
    opening_context: str = ""
    auto_fail_triggers: str = ""  # SPOILER
    pass_criteria: str = ""  # SPOILER


class Objection(BaseModel):
    """One row of the standalone Objections reference library.

    No foreign key to scenarios. Browsable reference only; never feeds the prompt.
    """

    category: str = ""
    objection: str = ""
    difficulty: str = ""  # Easy/Medium/Hard — unrelated to Scenario.level
    strong_response_pattern: str = ""
