---
name: testing-interview-ui
description: How to run and end-to-end test the AI Interview Agent FastAPI app and its browser UI (deterministic mode, interview flow, coverage sidebar, adversarial inputs).
---

# Testing the AI Interview Agent UI

## Running the app for tests
```bash
cd <repo>
env -u OPENAI_API_KEY .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- Unsetting `OPENAI_API_KEY` is important: with a key present the app runs in `openai`
  mode, and if the key has no credits every turn silently falls back to the deterministic
  engine anyway, which makes results non-reproducible. Verify with
  `curl -s 127.0.0.1:8000/api/health` → `"mode":"deterministic"`.
- A server may already be running on 8000 from a previous session; check
  `curl 127.0.0.1:8000/api/health` before starting another one. Starting uvicorn in an
  interactive shell session (`tty`) is more reliable here than backgrounding it with `&`.
- UI is served at `http://127.0.0.1:8000/` (static mount at `/ui`), no login required.

## Engine knobs that drive test expectations (app/config.py)
`MIN_QUESTIONS=8`, `MAX_QUESTIONS=12`, `MIN_DAYS_COVERED=4`, `MAX_FOLLOWUPS_PER_TOPIC=2`.
Override them via env vars to shorten a run (e.g. `MIN_QUESTIONS=2 MAX_QUESTIONS=3`) when
you only need to reach the final feedback panel quickly.

## Deterministic scoring (app/interview.py `_heuristic_assessment`)
Score depends only on word count and keyword overlap with the day's title/objectives/tools:
- `"I don't know."` or <8 words → score 1 → triggers a follow-up on the same topic.
- <25 words and <2 topic keywords → 2.
- ≥45 words and ≥4 topic keywords → 4 (this is what a "strong answer" needs).
So to advance quickly with strong answers, write ≥45 words reusing the day's topic
vocabulary that the question itself mentions.

## UI interaction gotchas
- The textarea and Send button are `disabled` while a turn is in flight. Do NOT type
  several answers back to back in one `type` action with embedded `\n` — keystrokes sent
  while the field is disabled are silently dropped and only one answer lands. Send one
  answer per action and wait ~3s between turns.
- Enter submits; Shift+Enter inserts a newline (`frontend/app.js` keydown handler).
- Whitespace-only input is ignored (trimmed) but is NOT cleared from the textarea.
- No clipboard tools (`xclip`/`xsel`) are installed, so "paste a long answer" tests must be
  done by typing the text with the computer `type` action (a couple of thousand characters
  types fine, in 1–2 chunks).
- Transcript text is HTML-escaped via `esc()` before `innerHTML`, so `<img src=x
  onerror=alert(1)>` renders literally — verify visually plus an empty browser console.
- The candidate `<select>` in the stripped DOM output can keep stale `selected="true"`
  attributes on more than one option; trust the rendered profile card, not that attribute.

## Known/possible defects to re-check
- The coverage sidebar's "N day(s) covered" comes from `InterviewSession.days_covered`,
  which adds the *current* slot's day when a question is pending. After the interview ends
  it can therefore over-count (e.g. "6 day(s) covered" with only 5 day rows and a feedback
  summary saying 5 days) and keep showing a stale "now on day X" line. Check this at the
  end of every run.
- Deterministic question templates interpolate curriculum objectives verbatim after
  "especially around", producing bare infinitives ("especially around understand how text
  is converted into vector embeddings"). Wording bug, not a functional one.

## Devin Secrets Needed
None. Tests must run *without* `OPENAI_API_KEY`.
