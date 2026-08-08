"""Run one full interview against a running server and print the transcript.

Usage:
    python scripts/smoke_interview.py [base_url] [candidate_id]
"""

from __future__ import annotations

import sys
import uuid

import httpx

ANSWERS = [
    "For the capstone I built a RAG assistant over internal docs: FastAPI backend, "
    "pgvector store, chunking at ~400 tokens with 60 token overlap, and a re-ranking step "
    "before the final prompt. The hardest decision was giving up on a single giant prompt "
    "and moving to retrieval plus a tool-calling agent.",
    "Embeddings map text into a vector space where cosine distance approximates semantic "
    "similarity. I used text-embedding-3-small, normalised the vectors, and evaluated "
    "retrieval with recall@5 on a hand-labelled set of 40 questions.",
    "I watched for stale index entries, so I versioned the embedding model in the metadata "
    "and re-embedded when the model changed. Without that, distances across model versions "
    "are not comparable and recall silently drops.",
    "Prompt engineering mattered most for structured outputs: I moved from free text to a "
    "JSON schema with function calling, which removed most parsing failures.",
    "For MCP I exposed three tools from a server, connected it to a client, and had the "
    "agent call them; the wins were a standard contract and not re-implementing glue code.",
    "Multi-agent orchestration: a planner and two workers with a shared scratchpad. I capped "
    "the loop at six steps because retries were burning tokens without improving answers.",
    "I honestly did not do the observability mission, but I would export traces per request, "
    "log retrieval hits and latency percentiles, and alert on answer-latency regressions.",
    "Deployment used Docker, a readiness probe on the model warmup, and a rollback to the "
    "previous image if error rate crossed one percent for five minutes.",
    "I would improve evaluation next: a golden set run in CI so prompt changes cannot ship "
    "unmeasured.",
    "Yes — the main lesson is that retrieval quality dominates model choice.",
] * 3


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    candidate_id = sys.argv[2] if len(sys.argv) > 2 else "CAND-001"
    session_id = f"smoke-{uuid.uuid4().hex[:8]}"

    with httpx.Client(base_url=base, timeout=120) as client:
        health = client.get("/api/health").json()
        print(f"[mode] {health['mode']} model={health.get('model')}\n")
        candidate = client.get(f"/api/candidates/{candidate_id}").json()
        body = client.post(
            "/api/interview", json={"sessionId": session_id, "candidate": candidate}
        ).json()
        print(f"AGENT: {body['reply']}\n")

        for answer in ANSWERS:
            if body.get("done"):
                break
            print(f"CANDIDATE: {answer}\n")
            body = client.post(
                "/api/interview", json={"sessionId": session_id, "message": answer}
            ).json()
            print(f"AGENT: {body['reply']}")
            progress = body.get("progress") or {}
            print(
                f"  [asked={progress.get('questionsAsked')} "
                f"days={progress.get('daysCovered')}]\n"
            )

    if not body.get("done"):
        print("interview did not finish within the scripted answers")
        return 1
    feedback = body["feedback"]
    print("=== FEEDBACK ===")
    print(feedback["summary"])
    for key in ("strengths", "gaps", "next"):
        print(f"\n{key}:")
        for item in feedback[key]:
            print(f"  - {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
