# Running the AI Interview Agent on your local machine

Step-by-step, from a clean machine to a completed interview in the browser.

---

## Step 0 — Prerequisites

| Requirement | Notes |
|---|---|
| Python **3.10 or newer** | `python3 --version` (Windows: `python --version`) |
| `pip` | Ships with Python; `python3 -m pip --version` to confirm |
| Git | Only needed to clone the repo |
| An OpenAI-compatible API key | **Optional.** Without it the agent runs in deterministic mode (see Step 6) |

No database, Docker, Node.js or build step is required. The UI is plain HTML/CSS/JS served
by the API.

---

## Step 1 — Get the code

```bash
git clone https://github.com/radhikasinghal-collab/AI_Interview_Agent.git
cd AI_Interview_Agent
```

---

## Step 2 — Create a virtual environment

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Your prompt should now be prefixed with `(.venv)`. Every following command assumes the
virtual environment is active.

> If PowerShell blocks activation, run
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` once in that terminal.

---

## Step 3 — Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements-dev.txt
```

`requirements.txt` = runtime only (FastAPI, Uvicorn, Pydantic, HTTPX).
`requirements-dev.txt` = runtime **plus** `pytest` and `ruff`. Install the dev file if you
also want to run tests and lint.

---

## Step 4 — (Optional) Configure the LLM

Skip this step to run without any API key.

macOS / Linux:

```bash
export OPENAI_API_KEY=sk-...
```

Windows (PowerShell):

```powershell
$env:OPENAI_API_KEY = "sk-..."
```

Any OpenAI-compatible endpoint works — point `OPENAI_BASE_URL` at it and set the model:

```bash
export OPENAI_BASE_URL=https://openrouter.ai/api/v1   # or Groq, Azure, local Ollama, ...
export OPENAI_MODEL=gpt-4o-mini
```

All tunables (interview length, follow-up budget, timeouts) are listed in the
**Configuration** table in [`README.md`](../README.md). Never commit your key.

---

## Step 5 — Start the server

```bash
uvicorn app.main:app --reload
```

Expected output ends with:

```
Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Leave this terminal running. To use a different port: `--port 8080`.

---

## Step 6 — Verify it is up

Open a second terminal (activate the venv again) and run:

```bash
curl http://127.0.0.1:8000/api/health
```

```json
{"status":"ok","mode":"deterministic","model":null,"curriculumDays":31,"candidates":20,"activeSessions":0}
```

* `"mode": "openai"` — a key was found; the model writes the questions and feedback.
* `"mode": "deterministic"` — no key (or the key fails); questions, scoring and feedback are
  rule-based from the curriculum objectives. The app is fully usable in this mode.

---

## Step 7 — Run an interview in the browser

1. Open <http://127.0.0.1:8000/>.
2. Pick a candidate in the left sidebar (their mission history and pass/retry/skip tags load).
3. Click **Start interview** — the agent asks its first question.
4. Type an answer and press **Enter** (Shift+Enter inserts a newline) for each question.
5. After at least 8 questions across at least 4 curriculum days, the agent finishes and
   renders the final feedback: *summary*, *strengths*, *gaps*, *next steps*.
6. **Restart interview** clears the transcript and begins a fresh session.

API console for manual calls: <http://127.0.0.1:8000/docs>.

---

## Step 8 — Drive the API directly (optional)

Start a session (a candidate can be referenced by bundled ID):

```bash
curl -s -X POST http://127.0.0.1:8000/api/interview \
  -H 'Content-Type: application/json' \
  -d '{"sessionId":"local-1","candidate":{"member":{"id":"CAND-004"}}}'
```

Answer a question — reuse the same `sessionId` for every turn:

```bash
curl -s -X POST http://127.0.0.1:8000/api/interview \
  -H 'Content-Type: application/json' \
  -d '{"sessionId":"local-1","message":"I chunked at 400 tokens with 50-token overlap because..."}'
```

Repeat until the response contains `"done": true` and a `feedback` object.

Scripted end-to-end run against the running server (prints the whole transcript, the
question count, the days covered and the final feedback):

```bash
python scripts/smoke_interview.py                              # defaults
python scripts/smoke_interview.py http://127.0.0.1:8000 CAND-004
```

---

## Step 9 — Tests and lint

```bash
pytest -q                            # no network access required
ruff check . && ruff format --check .
```

---

## Step 10 — Shut down

Press `Ctrl+C` in the server terminal, then `deactivate` to leave the virtual environment.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: No module named 'fastapi'` | Virtual environment not active, or Step 3 skipped. Re-activate and reinstall. |
| `Error loading ASGI app. Could not import module "app.main"` | You are not in the repository root. `cd` into `AI_Interview_Agent` and rerun. |
| `[Errno 48] Address already in use` / `10048` | Port 8000 is taken. Start with `--port 8080` and use that port in the URLs. |
| Health shows `"mode":"deterministic"` although a key is set | The key was exported in a *different* terminal than the server, or after the server started. Re-export it and restart Uvicorn. |
| Interview keeps working although your key is out of credits | By design: each failing model call degrades to the deterministic engine for that turn instead of breaking the interview. |
| `404` from `POST /api/interview` | Unknown `sessionId` — send a request with `candidate` first to create the session. |
| `422` from `POST /api/interview` | Empty `message`, or a candidate ID that is not in `candidates.json`. |
| Interview state disappeared | Sessions are in memory: restarting the server, or ~3h idle (`SESSION_TTL_SECONDS`), drops them. |
