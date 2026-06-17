# Vion — Sales-Training Simulator

A live, voice-based sales-training simulator for **Vion** (an Austrian real-asset
financial advisory firm). A human financial advisor practices phone calls against
an AI that role-plays a realistic prospect/client in spoken **English or German**,
in real time. The AI **never reveals it is an AI**. A separate evaluator scores the
call afterward (out of scope here).

The advisor picks a **scenario** (which links to a **persona**), reads a
spoiler-free brief, chooses a **language (English / German)**, clicks **Start
Call**, and talks live via microphone.

---

## How it works (architecture)

This is a **hybrid voice architecture**:

- **ElevenLabs Conversational AI ("Agents")** runs the live voice loop end-to-end:
  microphone → **Scribe STT** → LLM → **TTS** → playback, including **turn
  detection** and **barge-in / interruptions**. We do **not** hand-build the
  audio pipeline.
- The agent's "brain" is a **custom LLM**: an OpenAI-compatible endpoint pointed
  at **OpenRouter** running **DeepSeek V4 Flash**. So ElevenLabs *hears and
  speaks*; OpenRouter/DeepSeek *thinks* (plays the persona).
- Our **FastAPI backend** is the system-of-record around the call: it parses the
  spreadsheet, assembles the persona system prompt, resolves the per-persona
  voice, creates/tears down the ElevenLabs agent (injecting the custom-LLM
  config server-side), tracks the session, and accepts the final transcript.
- The **browser** connects to the ElevenLabs agent using a short-lived **signed
  URL** minted by the backend — so the `ELEVENLABS_API_KEY` *and* the
  spoiler-laden system prompt both stay on the server. A separate **control
  WebSocket** (browser ↔ FastAPI) carries Start/Mute/End and
  connection/listening/talking status only — not audio.

### Full data flow

```
Training_Library.xlsx                 Master_Prompt.md
        │                                    │
        ▼ (parsed at startup)                ▼ (template, fenced body)
   Personas + Scenarios + Objections    {{VARIABLE}} placeholders
        │                                    │
        └──────────► Scenario ──join on Persona Code──► Persona
                          │                                │
                          └──────────► Prompt Assembler ◄──┘
                                            │  (fills 14 vars, fails loud)
                                            ▼
                          assembled system prompt (contains spoilers)
                                            │
        POST /sessions ─────────────────────┤
                                            ▼
              ElevenLabs Agent (server-side): prompt + voice_id
                       + custom LLM = OpenRouter/DeepSeek
                                            │
                          signed URL ◄──────┘ (browser gets this, NOT the prompt)
                                            │
   Browser ──mic audio──► ElevenLabs Agents ──► Scribe STT ──► DeepSeek (OpenRouter)
        ▲                        │                                   │
        └──── TTS audio ◄────────┴──────────────◄────────────────────┘
   Browser ──control WS──► FastAPI  (Start / Mute / End + status only)
```

---

## Project structure

```
.
├── Training_Library.xlsx        # source of truth: Personas / Scenarios / Objections
├── Master_Prompt.md             # templated system prompt + variable definitions
├── backend/                     # FastAPI
│   ├── app/
│   │   ├── config.py            # env + fixed config (LANGUAGE_NOTES, paths, flags)
│   │   ├── main.py              # app factory, startup load, TTL sweeper
│   │   ├── dto.py               # response shapes incl. spoiler-free ScenarioBrief
│   │   ├── data/
│   │   │   ├── models.py        # Persona / Scenario / Objection
│   │   │   └── loader.py        # parse xlsx + validate the join (fail loud)
│   │   ├── services/
│   │   │   ├── assembler.py     # join + render Master_Prompt.md (fail loud)
│   │   │   ├── llm_client.py    # ONE OpenRouter module + custom-LLM config block
│   │   │   ├── elevenlabs_client.py  # ONE ElevenLabs module (Agents/STT/TTS/voices)
│   │   │   └── sessions.py      # SessionStore interface + in-memory + TTL
│   │   └── api/
│   │       ├── routes.py        # REST endpoints
│   │       └── ws.py            # control WebSocket
│   ├── persona_voices.json      # persona ID -> voice_id (NOT in the spreadsheet)
│   ├── requirements.txt
│   └── .env.example
└── frontend/                    # React + Vite + TypeScript
    ├── src/
    │   ├── App.tsx              # Train tab + Objection Library tab
    │   ├── api.ts               # REST/WS helpers
    │   ├── i18n.tsx             # EN/DE dictionary + language context
    │   └── components/          # ScenarioList / ScenarioBrief / CallPanel / LanguageToggle
    └── .env.example
```

---

## Setup

### Prerequisites
- Python 3.10+ (tested on 3.14)
- Node 18+

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env        # macOS/Linux: cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

The backend **boots cleanly with all keys blank.** Visit
`http://localhost:8000/health` — you'll see counts (15 personas / 60 scenarios /
42 objections) and `llm_configured: false`, `voice_configured: false`. REST works;
starting a live call just returns a clear "missing key" message until you add keys.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Vite proxies `/scenarios`, `/sessions`, `/ws`, etc. to the backend on `:8000`, so
there's nothing else to configure in dev.

---

## Where each API key goes

Both keys live in **`backend/.env`** (copied from `.env.example`). They are left
blank by default — paste yours in, then restart the backend.

| Key | What it powers | Where to get it |
|---|---|---|
| `OPENROUTER_API_KEY` | The persona's brain — DeepSeek V4 Flash via OpenRouter, injected as the agent's **custom LLM** | https://openrouter.ai/keys |
| `ELEVENLABS_API_KEY` | **Everything ElevenLabs**: Scribe STT + TTS + Conversational Agents (one key) | https://elevenlabs.io → Profile → API Keys |

Other useful `.env` values:

| Var | Default | Notes |
|---|---|---|
| `LLM_MODEL` | `deepseek/deepseek-v4-flash` | **Confirm the exact slug** on https://openrouter.ai/models and override if needed |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenAI-compatible base |
| `LLM_PROVIDER_SORT` | _(blank)_ | Blank defers to your OpenRouter account routing (set it to **Latency** there). A value adds a `:nitro`/`:floor` suffix that **overrides** the account sort. |
| `LLM_MAX_TOKENS` | `120` | Caps reply length — snappier phone replies, lower cost |
| `TTS_MODEL_ID` | `eleven_flash_v2` | English TTS model (real-time, ~75ms first audio) |
| `TTS_MODEL_ID_MULTILINGUAL` | `eleven_flash_v2_5` | TTS model for German (English-only `_v2` can't speak German) |
| `TURN_TIMEOUT` | `3` | "Take turn after silence" seconds (ElevenLabs default is 7) |
| `ELEVENLABS_AGENT_ID` | _(blank)_ | Optional: reuse a pre-made base agent instead of per-session creation |
| `DEFAULT_VOICE_ID` | `21m00Tcm4TlvDq8ikWAM` | Fallback voice if a persona has no mapping |
| `SESSION_TTL_SECONDS` | `3600` | Idle sessions are swept and their agents torn down |
| `EXPOSE_ASSEMBLED_PROMPT` | `false` | **Debug only.** When true, `POST /sessions` returns the full assembled prompt — which contains spoilers. Leave false. |

> **ElevenLabs custom-LLM note:** the backend configures the agent to call
> OpenRouter (base URL + model) as its custom LLM, so ElevenLabs — not the browser
> — talks to OpenRouter. The OpenRouter key is referenced as an **ElevenLabs
> workspace secret** named exactly **`openrouter_api_key`** (see `custom_llm_config()`
> in `backend/app/services/elevenlabs_client.py`). **Create that secret** in your
> ElevenLabs dashboard, or the agent's LLM calls will 401. `OPENROUTER_API_KEY` in
> `.env` is still required so the backend will create the agent at all. Payload
> construction is isolated in that one module for easy adjustment.

---

## Speech-to-text

STT is **ElevenLabs Scribe**, and it runs **inside the Agents conversation** — we
never call a standalone STT endpoint. The single `ELEVENLABS_API_KEY` covers it
along with TTS. (If you later want server-side transcription for the evaluator,
the standalone Scribe endpoint uses the same key — but v1 instead receives the
final transcript from the conversation via `POST /sessions/{id}/transcript`.)

---

## Language (English / German)

A toggle in the header switches **both** the UI chrome and the **spoken call
language** (persisted in `localStorage`). Choosing German:

- re-renders the UI in German via the i18n dictionary in
  [frontend/src/i18n.tsx](frontend/src/i18n.tsx);
- makes the AI prospect **speak German** — `POST /sessions` sends `language: "de"`,
  and the backend sets the agent's `language` to `de`, swaps the TTS model to the
  multilingual one (`TTS_MODEL_ID_MULTILINGUAL`; the English-only `eleven_flash_v2`
  can't speak German), and renders the prompt's language lines in German (via the
  `{{LANGUAGE_NAME}}` / `{{LANGUAGE_NOTES}}` variables).

**Content translation:** scenario/persona content (scenario type, persona role,
setup, objection text) is also translated. Since the library is English-only, the
`/scenarios`, `/scenarios/{id}/brief`, and `/objections` endpoints take a `?lang=`
param and translate the displayed fields **on the fly via the OpenRouter LLM,
cached to `backend/translations.<lang>.json`** — each unique string is translated
once, then served instantly and free. Proper nouns (names, "Vion") and amounts are
preserved. The cache file is plain JSON and **human-editable**: correct any wording
there and it persists. See
[backend/app/services/translator.py](backend/app/services/translator.py). With no
LLM key (or on failure) content gracefully falls back to English. Supported
languages live in `Settings.SUPPORTED_LANGUAGES`; an unsupported `language` on
`POST /sessions` returns `400`.

---

## Persona → voice configuration

Per-persona voices live in **`backend/persona_voices.json`**, keyed by persona
`ID` (`P1`…`P15`), **not** in the spreadsheet (the library stays read-only).

```jsonc
{
  "default": "21m00Tcm4TlvDq8ikWAM",
  "P1": "VR6AewLTigWG4xSOukaG",                                   // applies to every language
  "P2": { "en": "<english_voice_id>", "de": "<german_voice_id>" } // per-language (optional)
}
```

- To set a voice: ElevenLabs → **Voices** → pick/clone/add a voice → copy its ID →
  paste it under the persona's `ID`. Restart the backend; the next call uses it.
- A **plain string** applies to all languages; an **object** can give a per-language
  voice (e.g. a German-native voice in German mode). Resolution falls back:
  requested language → `en` → `"default"` → `DEFAULT_VOICE_ID`.
- Shipped values are ElevenLabs public voice ids roughly matched to each persona's
  gender/age — replace with your own cloned/library voices anytime.

---

## API reference

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Counts + whether keys are configured |
| `GET` | `/personas` | List personas |
| `GET` | `/scenarios?level=&persona=` | Scenarios with linked persona name/role + `Level`; includes `second_persona_code` |
| `GET` | `/scenarios/{id}/brief` | **Spoiler-free** brief (omits Hidden Facts / Pass Criteria / Auto-Fail Triggers) |
| `GET` | `/objections?category=` | Standalone Objections reference library |
| `POST` | `/sessions` | Assemble prompt, resolve voice, create agent, return `signed_url` + `control_ws` |
| `POST` | `/sessions/{id}/transcript` | Store the final transcript (for the evaluator) |
| `DELETE` | `/sessions/{id}` | End the call + tear down the agent |
| `WS` | `/ws/sessions/{id}` | Control socket: Start/Mute/End + listening/talking status |

---

## Latency tuning

Real-time responsiveness is tuned via env-overridable config:

- **Provider routing (biggest LLM lever):** in the OpenRouter dashboard →
  **Routing → Default Provider Sort = Latency (lowest first)**. Keep
  `LLM_PROVIDER_SORT=` **blank** so no `:nitro`/`:floor` model suffix overrides that
  account setting. This steers away from slow providers (the cause of occasional
  ~10s spikes).
- **`TURN_TIMEOUT=3`** — "take turn after silence" (ElevenLabs default 7s) → snappier.
- **`TTS_MODEL_ID=eleven_flash_v2`** — real-time English TTS (~75ms first audio).
- **`LLM_MAX_TOKENS=120`** — shorter phone replies, lower cost.

Diagnostic scripts (run from `backend/`, they read `.env`):

```bash
python -m scripts.latency_probe --runs 8   # LLM time-to-first-token + which provider + budget check
python -m scripts.tts_check                # verify ELEVENLABS_API_KEY + a persona voice -> out.mp3
python -m scripts.agent_inspect            # create an agent, read back its stored config, delete it
```

Realistic floor through OpenRouter→DeepSeek is ~2–2.5s end-to-end (LLM first token
is ~1.5s); true sub-2s isn't reachable via this hop.

---

## Deployment (publish a shareable link)

The backend **serves the built frontend**, so the whole app deploys as **one
container, one HTTPS URL** — no CORS, no separate frontend host. The included
[Dockerfile](Dockerfile) builds the frontend and runs the backend.

> **HTTPS is required** — browsers only allow microphone access on secure origins.
> Every host below gives you HTTPS automatically; the in-browser mic won't work
> over plain `http://` (except `localhost`).

### Option A — Render (GUI, needs a GitHub repo)
1. Push this project to a GitHub repo (`.env` is gitignored — keys never leave your machine).
2. Render → **New + → Blueprint**, point it at the repo (uses [render.yaml](render.yaml)).
3. Set **`OPENROUTER_API_KEY`** and **`ELEVENLABS_API_KEY`** in the dashboard.
4. Deploy → you get `https://vion-training.onrender.com`. Share that link.

### Option B — Fly.io (CLI, no GitHub needed)
```bash
# from the repo root, with flyctl installed:
fly launch --dockerfile Dockerfile   # detects the Dockerfile, creates the app
fly secrets set OPENROUTER_API_KEY=sk-or-...  ELEVENLABS_API_KEY=sk_...
fly deploy
```

### Don't forget (same as local, but on the host)
- **ElevenLabs workspace secret** named `openrouter_api_key` must exist (the agent's
  custom LLM uses it) — see the custom-LLM note above. The dashboard env vars are
  separate from this workspace secret.
- **OpenRouter account routing** = **Latency** still applies (it's account-level).
- The German content cache `backend/translations.de.json` is baked into the image,
  so already-translated strings are instant. New strings (e.g. a brief opened for
  the first time) translate live and are lost on redeploy — to make **all** German
  permanent, open each brief once locally, then rebuild so the fuller cache ships.

### ⚠️ Testers spend your credits
Every live call consumes **ElevenLabs** (STT/TTS) and **OpenRouter** (LLM) credits
on *your* accounts. Before sharing widely, set spend limits / alerts on both, and
consider Render's free tier (it sleeps when idle, which caps idle cost but adds a
~30–60s cold start on the first hit).

---

## Design decisions worth knowing

- **Scenario is the unit of a call.** It joins to a persona via `Persona Code` →
  Personas `ID`. The assembler fails loudly (naming the variable) rather than
  emitting a raw `{{...}}`.
- **`BACKSTORY_DETAILS` format:** a labeled concatenation of the persona's
  `Family`, `Holdings`, `Goal`, `Pain Point`, `Voice/Tone` in that fixed order,
  one label per non-empty field, e.g.
  `Family: Single. Holdings: EUR 22k savings account, no investments. Goal: …`.
- **`Level` (1–10) is the difficulty** used for filtering. The `Difficulty` column
  on the **Objections** sheet is unrelated and never conflated with it.
- **Objections sheet is reference-only.** It has no link to scenarios and never
  feeds the prompt; role-played objections come solely from the scenario's
  `Objections Deployed` column.
- **Spoiler safety is server-enforced.** The `/brief` DTO omits the three spoiler
  fields, and the assembled prompt is **not** returned to the browser (it's
  configured into the agent server-side). `EXPOSE_ASSEMBLED_PROMPT` can override
  this for local debugging only.
- **Dynamic opening.** No verbatim opening line is injected. The agent's
  `first_message` is empty, so the advisor speaks first and the persona reacts in
  character from `OPENING_CONTEXT` — matching "open dynamically."

### v1 limitation: second persona

Only 2 of 60 scenarios carry a `Second Persona Code` (e.g. a spouse on the call).
v1 role-plays the **primary** persona only. The field **is** exposed in
`/scenarios` and `/scenarios/{id}/brief` responses (not silently dropped), and the
UI flags it. Extension point for future two-voice / two-persona handling:
`elevenlabs_client._build_conversation_config` (agent/voice config) and the
assembler — a second agent or a multi-voice config would be added there.
