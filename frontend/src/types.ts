// Mirrors the backend DTOs (backend/app/dto.py).

export interface ScenarioListItem {
  id: string;
  level: number;
  scenario_type: string;
  persona_code: string;
  persona_name: string;
  persona_role: string;
  second_persona_code: string | null;
}

// Spoiler-free brief: no hidden_facts / pass_criteria / auto_fail_triggers.
export interface ScenarioBrief {
  id: string;
  level: number;
  scenario_type: string;
  setup: string;
  persona_code: string;
  persona_name: string;
  persona_role: string;
  second_persona_code: string | null;
}

export interface Objection {
  category: string;
  objection: string;
  difficulty: string;
  strong_response_pattern: string;
}

export interface StartSessionResponse {
  session_id: string;
  scenario_id: string;
  language: string;
  status: string;
  voice: { voice_id: string; persona_id: string };
  agent_id: string | null;
  signed_url: string | null;
  control_ws: string;
  system_prompt: string | null;
  warning: string | null;
}
