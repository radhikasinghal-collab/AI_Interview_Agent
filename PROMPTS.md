# AI Usage Log

## Initial Project Setup
**Model:** Devin AI


### Prompts Used:
1. "Create a FastAPI application for conducting AI technical interviews..."
2. "Add interview planning based on candidate missions..."
3. "Implement feedback generation..."

### Devin Responses:
[19:27, 09/08/2026] Radhika: Sent a secure request for OPENAI_API_KEY — paste it there when ready. I'll start building the agent now and wire the key in when it arrives.
[19:27, 09/08/2026] Radhika: Heads-up: the OpenAI key you provided returns insufficient_quota / "You have no credits remaining", so the live LLM path can't be verified — the agent falls back per-call to its deterministic engine, which works end-to-end. Add credits (or give me a key for another OpenAI-compatible endpoint, e.g. OpenRouter/Groq — OPENAI_BASE_URL is configurable) and I'll rerun with the real model. Building the PR now.
[19:27, 09/08/2026] Radhika: Agent built and PR up: https://github.com/radhikasinghal-collab/AI_Interview_Agent/pull/2 — adaptive interview loop over the candidate's mission history, POST /api/interview per the spec, plus a chat UI at /.

Blocker for the LLM mode: your key has no OpenAI credits, so the model path is only covered by tests with a stubbed provider; add credits (or a key for any OpenAI-compatible endpoint) and I'll rerun it live.

I can test the UI end-to-end in the browser (start interview, answer turns, check final feedback) — want me to record that?
[OFFER_TEST_APP]Test the interview UI[/OFFER_TEST_APP]

## Key Features Built by AI:
- Interview planning algorithm
- Turn-by-turn scoring system
- Feedback generation
- FastAPI endpoints