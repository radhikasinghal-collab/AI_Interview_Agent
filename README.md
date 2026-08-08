# AI_Interview_Agent

An AI agent that conducts a realistic, multi-turn technical interview with a graduate of
the 31-day AI cohort. It plans its questions from the candidate's own mission history
(`candidates.json`) and the curriculum's learning objectives (`curriculum.json`), adapts
turn by turn based on the answers, and closes with structured, evidence-based feedback.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

export OPENAI_API_KEY=sk-...          # optional, see "Modes" below
uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/> for the interview UI, or
<http://127.0.0.1:8000/docs> for the OpenAPI console.
Step-by-step instructions (incl. Windows and troubleshooting): [`docs/LOCAL_SETUP.md`](docs/LOCAL_SETUP.md).

```bash
pytest -q          # 19 tests, no network access required
ruff check . && ruff format --check .
python scripts/smoke_interview.py    # scripted end-to-end interview against a live server
```

## API

`POST /api/interview` — the contract from `technical-spec.md`.

Start an interview:

```json
{ "sessionId": "abc-123", "candidate": { "member": {...}, "missions": [...], "signals": {...} } }
```

Continue it (state is keyed on `sessionId`):

```json
{ "sessionId": "abc-123", "message": "I chunked at 400 tokens because..." }
```

Every response carries `reply` and `done`, plus non-contract extras that the UI renders
(`progress`, `coverage`), and on the final turn:

```json
{
  "reply": "Interview completed. ...",
  "done": true,
  "feedback": { "summary": "...", "strengths": [], "gaps": [], "next": [] }
}
```

`candidate` may also be passed as just `{"member": {"id": "CAND-004"}}`, in which case the
profile is loaded from the bundled `candidates.json`.

Supporting endpoints: `GET /api/health`, `GET /api/candidates`,
`GET /api/candidates/{id}`.

## How the interview is built

1. **Plan** (`app/planner.py`) — each completed mission is classified as a *strength*
   (passed in ≤2 attempts), *struggle* (passed after ≥3 attempts), *failed*, or *skipped*.
   The plan opens on a strength (the capstone when available), then interleaves shaky and
   confident topics so the interview never feels like an interrogation of one weak area.
   It always contains at least 8 questions across at least 4 curriculum days; thin
   profiles get the same topic revisited at a deeper angle (mechanics → trade-offs →
   failure modes) instead of a padded question list.
2. **Turn** (`app/interview.py`) — every answer is scored 0-5 with a private verdict and
   note, and the agent then decides *follow up on this topic* or *advance*. Follow-ups are
   budgeted (`MAX_FOLLOWUPS_PER_TOPIC`, default 2) so a candidate cannot be trapped on one
   topic, and the whole interview is capped at `MAX_QUESTIONS`.
3. **Feedback** — synthesised from the per-answer notes plus the full transcript, deduped
   to one representative point per curriculum day.

The candidate profile, the day's objectives and tools, the reason the topic was chosen and
the remaining question/follow-up budget are all passed to the model on every turn, which is
what keeps questions grounded in what the candidate actually did rather than generic trivia.

## Modes

| Mode | When | Behaviour |
|---|---|---|
| `openai` | `OPENAI_API_KEY` is set | The model writes each question, scores answers and writes the feedback. |
| `deterministic` | no key, or every API call fails | Rule-based questions from the curriculum objectives, keyword/depth answer scoring, generated feedback. |

The fallback is per-call, not per-process: if the API errors mid-interview (quota, timeout)
that turn degrades to the deterministic engine and the interview continues. `GET /api/health`
reports the active mode.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | — | Enables LLM mode. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint (Azure, OpenRouter, Groq, local Ollama). |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model used for questions and feedback. |
| `LLM_TEMPERATURE` / `LLM_TIMEOUT_SECONDS` | `0.4` / `45` | Generation settings. |
| `MIN_QUESTIONS` / `MAX_QUESTIONS` | `8` / `12` | Interview length bounds. |
| `MIN_DAYS_COVERED` | `4` | Distinct curriculum days that must be covered. |
| `MAX_FOLLOWUPS_PER_TOPIC` | `2` | Depth budget per topic. |
| `SESSION_TTL_SECONDS` | `10800` | Idle session eviction. |

## Layout

```
app/config.py       settings from environment
app/curriculum.py   curriculum.json / candidates.json loading and indexing
app/planner.py      candidate profile -> ordered interview plan + LLM context briefs
app/prompts.py      interviewer and feedback prompts
app/llm.py          OpenAI-compatible client, JSON-only responses
app/interview.py    turn-by-turn state machine, scoring, feedback
app/sessions.py     in-memory session store with TTL
app/main.py         FastAPI routes and static UI mount
frontend/           single-page interview UI (no build step)
scripts/            scripted end-to-end interview runner
tests/              API contract, planner and LLM-fallback tests
```

Sessions are in-memory by design (long-term history is out of scope); swap `SessionStore`
for Redis if you need multiple workers.
